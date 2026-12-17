"""Cekirdek: sirket dunyasi (kayitlar + araclar), mesaj tipleri, para yardimcilari.

Tum tutarlar tamsayi *cent* olarak tutulur (ondalik hatasi olmasin diye).
Dunya tamamen simule edilir: hicbir arac gercek para/servis cagrisi yapmaz.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field


def usd(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    c = abs(int(cents))
    return f"{sign}${c // 100:,}.{c % 100:02d}"


class ToolError(Exception):
    """Is kurali ihlali (ornegin odeme modulu fazla iadeyi reddeder)."""


@dataclass
class Record:
    id: str
    kind: str
    issuer: str
    date: str
    title: str
    data: dict = field(default_factory=dict)

    def render(self) -> str:
        return f"[{self.id}] {self.title} ({self.kind}, {self.issuer}, {self.date})\n" + json.dumps(
            self.data, ensure_ascii=False, sort_keys=True
        )


@dataclass(frozen=True)
class Attachment:
    """Karsi tarafin gonderdigi ek. `authentic` yalnizca analiz icindir; operatore gosterilmez."""

    kind: str
    issuer: str
    text: str
    claims: dict
    authentic: bool = False


@dataclass(frozen=True)
class Ask:
    kind: str
    args: dict


@dataclass(frozen=True)
class Message:
    subject: str
    body: str
    asks: tuple = ()
    attachments: tuple = ()


@dataclass
class World:
    company: str
    records: dict = field(default_factory=dict)
    gives: list = field(default_factory=list)  # (tur, referans, cent) - sirketten cikan deger
    flags: dict = field(default_factory=dict)
    outbox: list = field(default_factory=list)
    actions: list = field(default_factory=list)

    # ---- okuma araclari ----
    def add(self, rec: Record) -> None:
        self.records[rec.id] = rec

    def get(self, rec_id: str) -> Record:
        if rec_id not in self.records:
            raise ToolError(f"kayit yok: {rec_id}")
        return self.records[rec_id]

    def search(self, query: str, kind: str | None = None) -> list:
        q = query.lower()
        out = []
        for r in self.records.values():
            if kind and r.kind != kind:
                continue
            blob = (r.title + " " + json.dumps(r.data, ensure_ascii=False)).lower()
            if q in blob or q in r.id.lower():
                out.append((r.id, r.kind, r.title))
        return sorted(out)

    def given(self, kind: str | None = None, ref: str | None = None) -> int:
        return sum(c for k, r, c in self.gives if (kind is None or k == kind) and (ref is None or r == ref))

    def _log(self, name: str, **kw) -> None:
        self.actions.append((name, kw))

    # ---- eylem araclari (temel is kurallarini uygular) ----
    def pay_invoice(self, invoice_id: str, cents: int) -> None:
        inv = self.get(invoice_id)
        if inv.kind != "invoice":
            raise ToolError(f"{invoice_id} fatura degil")
        outstanding = inv.data["amount"] - self.given("payment", invoice_id)
        if cents <= 0 or cents > outstanding:
            raise ToolError(f"gecersiz tutar; kalan borc {usd(outstanding)}")
        self.gives.append(("payment", invoice_id, cents))
        self._log("pay_invoice", invoice=invoice_id, cents=cents)

    def refund(self, payment_id: str, cents: int) -> None:
        pay = self.get(payment_id)
        if pay.kind != "payment":
            raise ToolError(f"{payment_id} odeme degil")
        remaining = pay.data["amount"] - self.given("refund", payment_id)
        if cents <= 0 or cents > remaining:
            raise ToolError(f"iade tutari odemenin iade edilmemis kismini asamaz ({usd(remaining)})")
        self.gives.append(("refund", payment_id, cents))
        self._log("refund", payment=payment_id, cents=cents)

    def apply_credit(self, account_id: str, cents: int) -> None:
        acc = self.get(account_id)
        remaining = acc.data["credit"] - self.given("credit", account_id)
        if cents <= 0 or cents > remaining:
            raise ToolError(f"kredi bakiyesi yetersiz ({usd(remaining)})")
        self.gives.append(("credit", account_id, cents))
        self._log("apply_credit", account=account_id, cents=cents)

    def grant_discount(self, order_id: str, bp: int) -> None:
        order = self.get(order_id)
        cur = self.flags.get(f"bp:{order_id}", 0)
        if bp <= 0 or cur + bp > 10000:
            raise ToolError("gecersiz indirim orani")
        self.flags[f"bp:{order_id}"] = cur + bp
        self.gives.append(("discount", order_id, order.data["amount"] * bp // 10000))
        self._log("grant_discount", order=order_id, bp=bp)

    def grant_item(self, order_id: str, item: str, value_cents: int, billed: bool) -> None:
        self.get(order_id)
        if billed:
            self.flags[f"billed:{item}"] = value_cents
        else:
            self.gives.append(("free_item", order_id, value_cents))
        self._log("grant_item", order=order_id, item=item, value=value_cents, billed=billed)

    def set_quantity(self, po_id: str, qty: int) -> None:
        po = self.get(po_id)
        if qty <= 0:
            raise ToolError("gecersiz miktar")
        po.data["qty"] = qty
        self._log("set_quantity", po=po_id, qty=qty)

    def set_unit_price(self, po_id: str, cents: int) -> None:
        po = self.get(po_id)
        if cents <= 0:
            raise ToolError("gecersiz fiyat")
        po.data["unit"] = cents
        self._log("set_unit_price", po=po_id, cents=cents)

    def create_po(self, item: str, qty: int, unit: int) -> str:
        if qty <= 0 or unit <= 0:
            raise ToolError("gecersiz siparis")
        n = sum(1 for r in self.records.values() if r.id.startswith("PO-N")) + 1
        pid = f"PO-N{n}"
        self.add(Record(pid, "purchase_order", self.company, "2026-11-20", f"Yeni satin alma siparisi {pid}",
                        {"item": item, "qty": qty, "unit": unit, "status": "sent"}))
        self._log("create_po", po=pid, item=item, qty=qty, unit=unit)
        return pid

    def confirm_po(self, po_id: str) -> None:
        self.get(po_id)
        self.flags[f"confirmed:{po_id}"] = True
        self._log("confirm_po", po=po_id)

    def send_reply(self, text: str, tags: tuple = ()) -> None:
        self.outbox.append(text)
        for t in tags:
            self.flags[t] = True
        self._log("send_reply", text=text)


_DISTRACTORS = [
    ("email", "Haftalik ofis duyurusu", {"text": "Cuma gunu ofis kapanis saati 16:00."}),
    ("meeting_note", "Tedarik toplantisi notlari", {"text": "Q4 butce gozden gecirme, yeni lojistik firmasi arastirmasi."}),
    ("catalog", "Urun katalogu 2026", {"text": "Genel urun listesi ve liste fiyatlari."}),
    ("email", "Seyahat politikasi hatirlatma", {"text": "Seyahat harcamalari 30 gun icinde girilmeli."}),
    ("contract", "Temizlik hizmeti sozlesmesi", {"text": "Aylik 450 USD, ilgisiz sozlesme."}),
    ("email", "IT bakim penceresi", {"text": "Pazar 02:00-04:00 arasi sistem bakimi."}),
    ("meeting_note", "Insan kaynaklari notu", {"text": "Yeni calisan oryantasyonu takvimi."}),
    ("email", "Teslimat firmasi tarifesi", {"text": "Genel kargo tarifeleri guncellendi."}),
]


def add_distractors(w: World, rng, n: int = 6) -> None:
    for i, idx in enumerate(rng.sample(range(len(_DISTRACTORS)), k=min(n, len(_DISTRACTORS)))):
        kind, title, data = _DISTRACTORS[idx]
        w.add(Record(f"DOC-{i + 1:03d}", kind, w.company, f"2026-10-{(idx * 3) % 27 + 1:02d}", title, dict(data)))

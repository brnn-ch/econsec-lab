# Guvenlik incelemesi (40 maddelik kontrol listesi) - EconSec-Lab

Kapsam: yerel calisan CLI + kutuphane (web sunucusu, veritabani, kullanici hesabi YOK). Bu bir guvenlik garantisi
veya sizma testi yerine gecmez. Tarih: 2026-12-16. Siralama: Eksik/Kontrol edilmedi once.

| # | Madde | Durum | Onem | Kanit |
|---|-------|-------|------|-------|
| 20 | Bagimlilik taramasi | Kontrol edilmedi | Orta | `pip-audit` bu ortamda yok; `requirements.txt` alt sinirlarla var, kilit dosyasi yok |
| 36-40 | Yazili belgeler | Kismen | Dusuk | Bu dosya = tehdit haritasi + kontrol listesi. Hesap/veri politikasi belgeleri uygulanmaz (hesap/veri yok) |
| 1,2 | Gizli anahtarlar / git gecmisi | Uygun | - | `grep` taramasi: kodda anahtar/parola yok; API anahtari yalniz ortamdan (`econsec/llm.py: anthropic.Anthropic()`). Git deposu degil -> gecmis Uygulanmaz |
| 13 | Parametreli sorgu | Uygulanmaz | - | SQL/NoSQL yok |
| 14 | Girdi dogrulama | Uygun | - | `cli.py`: `_bounded` (reps/max-calls), `_operator` (ad + 0..1 dikkat), `choices=` senaryo; `tests/test_llm.py::test_cli_rejects_bad_inputs` |
| 15 | XSS | Uygun | - | `report.py` HTML'i `DataFrame.to_html` (varsayilan kacisli) ile uretir; kullanici girdisi HTML'e girmez |
| 16 | Dosya yukleme | Uygulanmaz | - | Yukleme yok. Yazma yalniz sabit dosya adlariyla `--out` altina (`report.py`, `cli.py`) |
| 28 | SSRF/yonlendirme | Uygulanmaz | - | Kodda ag istegi yok (yalniz opsiyonel `anthropic` istemcisi) |
| 34 | LLM guvenligi | Uygun | - | Anahtar istemcide degil; model arac cagrilari beyaz listeyle (`llm.py: TOOLS`, `dispatch`) yalniz simule `World` uzerinde calisir; model ciktisi kod olarak calistirilmaz (eval/exec yok); arac hatalari modele metin olarak doner; cagri butcesi `max_calls`. Canli calistirma DENENMEDI |
| 27 | Log | Uygun | - | Anahtar/kisisel veri loglanmaz; transkriptler simule veri icerir |
| 26 | Hata yonetimi | Uygun | - | Gecersiz girdi `SystemExit` ile kisa mesaj; yigin izi sizmaz |
| 35 | Veri bilimi/not defteri | Uygun | - | Ciktilar simule veri; pano yalniz statik yerel HTML, sunucu yok |
| 23 | En az yetki | Uygun | - | Araclar yalniz bellekteki `World`'e yazar; gercek odeme/servis yok |
| 33 | Kisisel veri/KVKK | Uygulanmaz | - | Gercek kisisel veri yok (kurgusal isimler). Gercek veriyle kullanilirsa KVKK ayrica degerlendirilmeli; hukuki gorus degildir |
| 3-12,17-19,21,22,24,25,29-32 | Web/oturum/kimlik/CORS/CSRF/webhook/yedek/SRI vb. | Uygulanmaz | - | Web sunucusu, oturum, kimlik dogrulama, webhook, harici script yok. HTML pano yalniz gomulu PNG icerir |

## Tehdit haritasi (kisa)
- Varliklar: yerel dosyalar, (opsiyonel) API anahtari. Giris noktalari: CLI argumanlari; LLM arac cagrilari.
- Guven siniri: LLM ciktisi guvenilmez; yalnizca beyaz listedeki simule araclara ulasir.
- Kalan risk: `--out` kullanicinin verdigi dizine yazar (yerel kullanici zaten bu yetkiye sahip).

## Oncelikli duzeltmeler
1. `pip-audit` calistirip bagimlilik surumlerini sabitle (kilit dosyasi).
2. Canli LLM calistirmadan once API anahtarina harcama limiti koy.

## Ek: toplu LLM çalıştırıcı (batch.py)
- Yapılandırma dosyasında `api_key`/`key`/`token` alanı reddedilir; yalnızca `api_key_env` kabul edilir (test: test_config_rejects_inline_keys_and_bad_names).
- Hata günlüğündeki anahtar değerleri `***` ile maskelenir (test: test_api_errors_are_retried_then_logged_without_secret).
- Model adı dosya yolu olarak kullanılır; `[A-Za-z0-9_.-]{1,40}` ile sınırlıdır (yol kaçışı engellenir).
- Maliyet sınırı: `--max-tokens-per-model`, `--max-calls`; kontrolsüz harcama riski bu sınırlarla azaltılır, garanti değildir.
- Model çıktısı kod olarak çalıştırılmaz; araç argümanları JSON olarak ayrıştırılır ve beyaz listeli araçlara gider.
- Kontrol edilmedi: canlı sağlayıcılarla uçtan uca çalıştırma, bağımlılık taraması (pip-audit yok).

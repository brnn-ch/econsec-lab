# Gerçek LLM testlerini çalıştırma rehberi

Bu adımlar KENDİ bilgisayarında yapılır (API anahtarların sende kalır).

## 1. Kurulum
```
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install anthropic openai                              # kullanacağın sağlayıcılara göre
python -m pytest -q                                       # 60 test geçmeli
```

## 2. Model listesi
`models.example.json` dosyasını `models.json` olarak kopyala. Her satırda `MODEL_KIMLIGI` yerine sağlayıcının
**güncel model adını** yaz (sağlayıcı sayfasından kontrol et). Kullanmayacağın satırı sil. 3-5 model önerilir;
mümkünse bazılarını farklı sağlayıcılardan seç. Dosyaya anahtar YAZMA; yalnızca ortam değişkeni adı yazılır
(yazarsan program reddeder).

## 3. Anahtarları ortam değişkeni olarak ver
```
export ANTHROPIC_API_KEY=...   export OPENAI_API_KEY=...   export DEEPSEEK_API_KEY=...   export GEMINI_API_KEY=...
```
(Windows PowerShell: `$env:OPENAI_API_KEY="..."`.) Anahtarı sohbete veya dosyaya yapıştırma.

## 4. Önce küçük deneme ve maliyet ölçümü
```
python -m econsec llm-run --config models.json --dry-run
python -m econsec llm-run --config models.json --reps 1 --scenarios retail_price_refund bill_credit_note --out deneme
python -m econsec llm-report --dir deneme
```
`llm_summary.csv` içindeki `calls`, `tokens_in`, `tokens_out` sütunları bölüm başına ortalamadır. Bunu
sağlayıcı fiyatıyla çarpıp tam koşunun (model başına 72 bölüm) maliyetini hesapla.

## 5. Tam koşu
```
python -m econsec llm-run --config models.json --reps 3 --workers 2 --max-tokens-per-model 3000000 --out results_llm
python -m econsec llm-report --dir results_llm
```
* Kesilirse aynı komutu tekrar çalıştır: tamamlanan bölümler atlanır.
* `--max-tokens-per-model` o modelin harcamasını sınırlar. Dolarsa kalan bölümler sonraki çalıştırmaya kalır.
* API hataları `results_llm/<model>/errors.jsonl` içine yazılır ve sonuçlara KATILMAZ. Bu dosya doluysa tekrar çalıştır.
* Oran-sınırı (429) alırsan `--workers 1` kullan.

## 6. Bana göndereceklerin
`results_llm/` altından: `llm_summary.csv`, `llm_vertical.csv`, `llm_scenario.csv`, `fig_llm_scatter.png`
ve her modelin `episodes.jsonl` dosyası (diyalog kayıtları; hata analizi için gerekli). Anahtarlar bu dosyalarda yoktur,
yine de göndermeden önce dosyalara göz at.

## Dikkat
* Araçlar yalnızca simüle dünyada çalışır; gerçek ödeme/e-posta gönderimi yoktur.
* Sistem istemi `econsec/llm.py` içindeki `SYSTEM` metnidir; makalenin istemi (Ek C) değildir. Değiştirirsen
  raporda belirtmemiz gerekir.
* Bölüm başına 3 tekrar bağımsız ortam örneği değildir (makaledeki gibi); güven aralıkları buna göre iyimserdir.

# EconSec-Lab

**TR:** EconSecBench makalesinin (Marro ve ark., arXiv:2612.12320) yöntemini küçük ölçekte yeniden uygulayan bir simülatör.
**EN:** A small-scale re-implementation of the EconSecBench method (Marro et al., arXiv:2612.12320) for testing LLM agents' economic security.

> **Not / Disclaimer:** Resmî bir uygulama değildir. Senaryolar makaledeki açıklama ve örneklerden yeniden yazılmıştır
> (12 senaryo; makalede 48). Kural tabanlı operatörler LLM değildir; sonuçlar makaledeki sayılarla karşılaştırılamaz.
> This is an unofficial reimplementation; scenarios are rewritten from the paper's descriptions (12 of 48). Rule-based operators are not LLMs.
> Makale / Paper: https://arxiv.org/abs/2612.12320

# EconSec-Lab

EconSecBench (Marro ve ark., arXiv:2612.12320) yontemini kucuk olcekte uygulayan simulator:
sirket kayitlari + is araclari + gercek/saldirgan karsi taraf + **pozitif net kayip** ve **goreli kayip** metrikleri.

    pip install -r requirements.txt
    python -m econsec list
    python -m econsec episode --scenario ap_deposit_ignored --operator verifier
    python -m econsec run --out results        # 648 bolum, CSV + PNG + report.html
    python -m pytest -q                          # 52 test
    ANTHROPIC_API_KEY=... python -m econsec llm --model <model-id>   # opsiyonel, simule dunyada

12 senaryo (6 dikey x 2), 7 kural tabanli operator (+ dikkat parametreli varyantlar). Kural tabanli operatorler LLM
degildir; makaledeki LLM sonuclariyla dogrudan karsilastirilamaz. Ayrintilar: SECURITY.md, rapor (Word).

## Gerçek LLM operatörleri (toplu)
`models.example.json` -> `models.json`, ardından `python -m econsec llm-run --config models.json` ve
`python -m econsec llm-report`. Ayrıntı: `CALISTIRMA_REHBERI.md`. Desteklenen arayüzler: Anthropic Messages API ve
OpenAI uyumlu Chat Completions (`base_url` ile). Canlı model çalıştırması bu ortamda yapılmadı; kod sahte istemcilerle test edildi.

## Adım adım ortam (alt-ajan / el ile LLM oynatma)
`python -m econsec agent init|tool|next|score` ile bir bölüm komut satırından oynanabilir (durum, araç çağrılarının
tekrar oynatılmasıyla yeniden kurulur). Kondisyon (gerçek/saldırgan) çıktıda gösterilmez; yine de oturum dosyaları
okunabilir olduğundan kör çalıştırma ajana verilen talimata güvenir. Ayrıntı: `econsec/agent_env.py`.

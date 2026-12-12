# ucuz-isci MCP

Claude (şef) düşünür ve onaylar; bedava/ucuz modeller (işçi) büyük dosya okur, ham taslak yazar.
Tek dosya, bağımlılık yok (Python 3).

## Araçlar
- `dosya_oku_ozetle` — büyük dosyaları işçi okur, Claude'a sadece cevap döner. Toplam < 6000 karakterse reddeder (küçük işte gidiş-dönüş daha pahalı).
- `taslak_yaz` — uzun/toplu taslak (10+ hook, 300+ kelime). Kısa işleri Claude kendisi yazar.
- `isci_durum` — aktif sağlayıcılar ve harcanan token.

## Sağlayıcı sırası (bedava kota, Kasım–Aralık 2026 kaynaklarına göre)
| # | Sağlayıcı | Bedava kota | Anahtar değişkeni |
|---|---|---|---|
| 1 | Cerebras | ~1M token/gün (bazı kaynaklar: kart isteyen deneme) | CEREBRAS_API_KEY |
| 1b | Z.ai GLM-4.7-Flash | tamamen $0, 200K bağlam, aynı anda 1 istek | ZAI_API_KEY |
| 2 | Groq | 1.000 istek/gün, ~200K token/gün (gpt-oss-120b) | GROQ_API_KEY |
| 3 | Google Gemini | model başına; flash-lite en cömert | GEMINI_API_KEY |
| 4 | ~~Mistral~~ | ücretsiz API kapalı (402, abonelik istiyor) — sıradan çıkarıldı | MISTRAL_API_KEY |
| 5 | OpenRouter `:free` | 50 istek/gün (10$ yüklersen 1.000) | OPENROUTER_API_KEY |
| 6 | NVIDIA NIM | ~1.000 istek/gün | NVIDIA_API_KEY |
| 7 | Cloudflare Workers AI | 10.000 neuron/gün | CLOUDFLARE_API_KEY + CLOUDFLARE_ACCOUNT_ID |
| 8 | Ollama (yerel) | sınırsız, kendi bilgisayarın | OLLAMA_ON=1 |

Anahtarı olmayan atlanır; kota dolan (429) ya da hata verenden sonrakine geçilir. Sıra: `ISCI_SIRA=groq,gemini,...`
Not: bedava katmanların çoğu (Gemini dahil) istemleri eğitimde kullanabilir; gizli veri gönderme.

## Kurulum
```
claude mcp add ucuz-isci -e GROQ_API_KEY=... -e GEMINI_API_KEY=... -- python3 /yol/ucuz_isci_mcp.py
```

Denendi, sıradan çıkarıldı (kod duruyor, `ISCI_SIRA` ile eklenebilir):
- Mistral: 402, ücretsiz API kapalı.
- SambaNova: 402 "payment method required"; GLM-5.3 503 aşırı yoğun. Ayrıca ticari kullanım yasak.

## Hızlı kurulum
- Laptop: anahtarları ortam değişkeni yap, `CLOUDFLARE_ACCOUNT_ID` da ekle, sonra `bash install.sh`
- Bulut oturumu: `ISCI_BULUT=1 CLOUDFLARE_ACCOUNT_ID=... bash install.sh` (anahtarlar ortamda kayıtlı, proxy ekler)

Not: Gemini sıranın sonunda tutulur; kotası ses ve video işleri için ayrılmıştır.

## medya_analiz (v0.3)
Video/ses dosyasını **sadece Gemini**'ye izletir/dinletir, zaman damgalı cevap verir (kurgu: sahne dökümü, transkript, kesme noktası, ses sorunu).
- Büyük dosyalar ffmpeg ile küçültülür (360p, 2 fps, mono ses); `baslangic`/`bitis` (saniye) ile aralık kesilir.
- ffmpeg gerekir. Model: `GEMINI_MEDYA_MODEL` (varsayılan gemini-3.5-flash-lite).
- Test: 42,8 MB 1080p video → 0,5 MB, süre ve içerik doğru; ses transkripti zaman damgalı.

# Futbol Tahmin Modeli

2010'dan günümüze UEFA sıralamasında ilk 15 ligdeki maç verilerini toplayıp, özel takım gücü hesaplamaları ve maç olasılık / senaryo simülasyonları yapan proje.

## Kurulum

1. Sanal ortam oluşturun ve aktifleştirin (Windows PowerShell):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Gerekli paketleri yükleyin:
   ```powershell
   pip install -r requirements.txt
   ```

3. 2010'dan bugüne maç verilerini indirip SQLite veritabanını (`data/matches.db`) oluşturun:
   ```powershell
   python -m src.fetch_data
   ```

4. Web arayüzünü başlatın:
   ```powershell
   streamlit run app.py
   ```

## Proje Yapısı

```text
futbol-tahmin-modeli/
├── app.py                # Streamlit web arayüzü
├── requirements.txt      # Python bağımlılıkları
├── data/                 # SQLite veritabanı ve ham CSV dosyaları (Git'e eklenmez)
└── src/
    ├── config.py         # Lig tanımları (UEFA ilk 15) ve ayarlar
    ├── database.py       # SQLite şema ve sorgu yardımcıları
    ├── fetch_data.py     # football-data.co.uk veri indirme ve aktarım
    └── model.py          # Modüler takım gücü ve maç olasılık modeli (başlangıç Elo)
```

## Notlar

- `src/model.py` içindeki başlangıç Elo mantığı, kendi özel takım gücü formülünüzü kolayca entegre edebilmeniz için modüler olarak tasarlandı.
- Veri kaynağı: [xgabora/Club-Football-Match-Data](https://github.com/xgabora/Club-Football-Match-Data) (Football-Data.co.uk ve ClubElo kaynaklarından derlenmiş, 2010–Eylül 2026 arası temizlenmiş veri seti). Bazı liglerin (ör. Çekya, İsrail) kapsama durumu veritabanı özetinde açıkça gösterilir.

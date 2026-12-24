# Manuel Maç Verisi Ekleme Rehberi (`MANUAL_DATA_GUIDE.md`)

Bu rehber, **Futbol Tahmin Modeli** veritabanındaki (`data/matches.db`) eksik sezon veya maçları **kod yazmanıza gerek kalmadan** kendi bilgisayarınızda Excel, metin düzenleyici (Notepad / VS Code) veya Streamlit web arayüzü üzerinden nasıl tamamlayacağınızı adım adım anlatır.

---

## 1. Hangi Dosyayı Kullanmalıyım?

Projede `data/` klasörü altında iki hazır CSV dosyası bulunur:

| Dosya Yolu | Amaç | Veritabanına Aktarılır mı? |
| :--- | :--- | :--- |
| **`data/manual_matches.csv`** | **Sizin dolduracağınız asıl dosya.** Başlangıçta yalnızca sütun başlıklarını içerir, içi boştur. | **Evet** (`--import` komutu bu dosyayı okur ve `source='manual'` olarak kaydeder). |
| `data/manual_matches_example.csv` | Sütunların nasıl göründüğünü gösteren **2 satırlık örnek dosya**. | **Hayır** (yalnızca görsel referanstır). |

> **İpucu:** `data/manual_matches.csv` dosyasını yanlışlıkla silerseniz terminalde `.\.venv\Scripts\python.exe -m src.data_gaps --init-csv` komutunu çalıştırarak temiz şablonu tek tıkla yeniden oluşturabilirsiniz.

---

## 2. Mevcut Veritabanındaki Eksik Veriler Özeti

`python -m src.data_gaps --report` komutuyla **76.813 maç** ve **22 lig/turnuva** üzerinde yapılan gerçek analize göre öncelikli eksikler şunlardır:

### A) Lig ve Turnuva Eksik Tablosu (Özet)

| Öncelik | Kod | Ülke / Kurum | Lig / Turnuva | Mevcut Maç | Eksik Dönem / Sezon | Tarih Kalite Notu |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| **Kritik** | `CZE` | Çekya | Czech First League | 106 | `2010-2011` .. `2025-2026` tam eksik (16 sezon) | 2026-27 temiz; geçmiş arşiv yok |
| **Kritik** | `ISR` | İsrail | Ligat ha'Al | 103 | `2010-2011` .. `2025-2026` tam eksik (16 sezon) | 2026-27 temiz; geçmiş arşiv yok |
| **Kritik** | `EL` | UEFA | UEFA Avrupa Ligi | 1.084 | `2010-2011` .. `2019-2020` (10 sezon) tam eksik; `2025-2026` ana aşama eksik (82 eleme maçı) | 384 gün boşluk (`2025-08` → `2026-09`) |
| **Yüksek** | `G1` | Yunanistan | Super League Greece | 3.382 | `2011-2012`, `2022-2023`, `2023-2024` tam eksik; `2024-2025` kısmi (156 maç) | 496 gün ve 920 gün veri boşluğu |
| **Yüksek** | `DNK` | Danimarka | Superliga | 2.736 | `2010-2011`, `2025-2026` tam eksik; `2011-2012` (25 maç) ve `2024-2025` (68 maç) kısmi | Şüpheli GG/AA gün-ay kayması (2012-2024) + 593 gün boşluk |
| **Yüksek** | `POL` | Polonya | Ekstraklasa | 3.671 | `2010-2011`, `2025-2026` tam eksik; `2011-2012` (26 maç), `2024-2025` (109 maç), `2026-2027` başı kısmi | Şüpheli GG/AA gün-ay kayması (2012-2024) + 642 gün boşluk |
| **Yüksek** | `NOR` | Norveç | Eliteserien | 3.347 | `2010`, `2011`, `2025` tam eksik; `2024` kısmi (192 maç) | Şüpheli GG/AA gün-ay kayması (Ocak/Şubat'ta %100 gün≤12) + 462 gün boşluk |
| **Yüksek** | `SWZ` | İsviçre | Super League | 2.378 | `2010-2011`, `2025-2026` tam eksik; `2011-2012` (23 maç) ve `2024-2025` (60 maç) kısmi | Şüpheli GG/AA gün-ay kayması (2012-2024) + 597 gün boşluk |
| **Yüksek** | `AUT` | Avusturya | Bundesliga | 2.402 | `2010-2011`, `2025-2026` tam eksik; `2011-2012` (23 maç) ve `2024-2025` (59 maç) kısmi | Şüpheli GG/AA gün-ay kayması (2012-2024) + 603 gün boşluk |
| **Orta** | `P1` | Portekiz | Primeira Liga | 4.647 | `2011-2012` tam eksik (0 maç) | 461 gün boşluk (`2011-05` → `2012-08`) |
| **Orta** | `CL` | UEFA | Şampiyonlar Ligi | 2.287 | `2010-2011` tam eksik (0 maç) | Temiz (`2011-12` sonrası tam) |
| **Orta** | `CONF` | UEFA | Konferans Ligi | 1.199 | `2025-2026` grup/eleme sonrası ana aşama eksik (256 eleme maçı var; turnuva 2021-22'de kuruldu) | 413 gün boşluk (`2025-08` → `2026-10`) |
| **Düşük** | `SC0` | İskoçya | Premiership | 3.806 | `2024-2025` son 28 play-off maçı eksik (200/228 maç) | Temiz |
| **Düşük** | `E0, I1, SP1, D1, F1, B1, N1, T1, CWC` | Büyük Ligler & FIFA | 9 Lig / Kupa | 45.665 | **Eksik tam sezon yok** (`2010-2011` .. `2026-2027` güncel) | Temiz (`YYYY-MM-DD` tutarlı) |

### B) İstatistik Sütunları Doluluk Özeti
- **Bahis Oranları (`home_odds`, `draw_odds`, `away_odds`)**: **%90,97 dolu** (`CL, EL, CONF, CWC, CZE, ISR` kaynaklarında oran yok).
- **Kaynak Elo (`home_elo`, `away_elo`)**: **%81,21 dolu** (modelimiz kendi birleşik Elo puanını sıfırdan hesapladığı için boş olması modeli bozmaz).
- **İlk Yarı Skorları (`ht_home_goals`, `ht_away_goals`)**: **%79,91 dolu** (`DNK, POL, NOR, SWZ, AUT, CZE, ISR` liglerinde %0).
- **Şut & İsabetli Şut (`home_shots`, `home_shots_target`)**: **%63,44 dolu**.

---

## 3. Sütun Yapısı ve Kurallar (`data/manual_matches.csv`)

Dosyada toplam **16 sütun** yer alır. İlk **7 sütun zorunlu**, kalan **9 sütun isteğe bağlıdır** (bilmiyorsanız boş bırakabilirsiniz).

### Zorunlu Sütunlar (Mutlaka Doldurulmalı)

| Sütun Adı | Açıklama | Beklenen Biçim | Örnek |
| :--- | :--- | :--- | :--- |
| `league_code` | Lig veya turnuva kodu | Tablodaki 22 geçerli koddan biri | `G1`, `T1`, `DNK`, `CL` |
| `season` | Sezon etiketi | `YYYY-YYYY` (Norveç/CWC için `YYYY` de olur) | `2023-2024` veya `2025` |
| `match_date` | Maç tarihi | **`YYYY-MM-DD`** (Yıl-Ay-Gün, ISO standart) | `2023-10-22` |
| `home_team` | Ev sahibi takım adı | Metin (ev sahibi ile deplasman aynı olamaz) | `Olympiakos` |
| `away_team` | Deplasman takım adı | Metin | `Panathinaikos` |
| `home_goals` | Maç sonu ev sahibi golü | `0` veya pozitif tam sayı | `1` |
| `away_goals` | Maç sonu deplasman golü | `0` veya pozitif tam sayı | `3` |

### İsteğe Bağlı Sütunlar (Yoksa Boş Bırakılabilir)

| Sütun Adı | Açıklama | Kural | Örnek |
| :--- | :--- | :--- | :--- |
| `ht_home_goals` | İlk yarı ev sahibi golü | Tam sayı (`home_goals` değerinden büyük olamaz; ikisi birlikte girilmelidir) | `1` |
| `ht_away_goals` | İlk yarı deplasman golü | Tam sayı (`away_goals` değerinden büyük olamaz; ikisi birlikte girilmelidir) | `1` |
| `home_shots` | Ev sahibi toplam şut | Negatif olmayan tam sayı | `12` |
| `away_shots` | Deplasman toplam şut | Negatif olmayan tam sayı | `11` |
| `home_shots_target` | Ev sahibi isabetli şut | Tam sayı (`home_shots` değerinden büyük olamaz) | `4` |
| `away_shots_target` | Deplasman isabetli şut | Tam sayı (`away_shots` değerinden büyük olamaz) | `6` |
| `home_odds` | Ev sahibi kazanır bahis oranı (MS 1) | `1.00`'dan büyük ondalık sayı (`2.15` veya `2,15`) | `2.15` |
| `draw_odds` | Beraberlik bahis oranı (MS X) | `1.00`'dan büyük ondalık sayı | `3.25` |
| `away_odds` | Deplasman kazanır bahis oranı (MS 2) | `1.00`'dan büyük ondalık sayı | `3.40` |

### Geçerli Lig ve Turnuva Kodları (22 Kod)

- **UEFA İlk 15 Yerel Lig:** `E0` (İngiltere), `I1` (İtalya), `SP1` (İspanya), `D1` (Almanya), `F1` (Fransa), `P1` (Portekiz), `B1` (Belçika), `N1` (Hollanda), `T1` (Türkiye), `G1` (Yunanistan), `CZE` (Çekya), `DNK` (Danimarka), `POL` (Polonya), `NOR` (Norveç), `ISR` (İsrail)
- **Ek Avrupa Ligleri:** `SWZ` (İsviçre), `AUT` (Avusturya), `SC0` (İskoçya)
- **Uluslararası Kupalar:** `CL` (Şampiyonlar Ligi), `EL` (UEFA Avrupa Ligi), `CONF` (Konferans Ligi), `CWC` (FIFA Dünya Kulüpler Kupası)

### Örnek CSV Görünümü (`data/manual_matches_example.csv`)

```csv
league_code,season,match_date,home_team,away_team,home_goals,away_goals,ht_home_goals,ht_away_goals,home_shots,away_shots,home_shots_target,away_shots_target,home_odds,draw_odds,away_odds
G1,2023-2024,2023-10-22,Olympiakos,Panathinaikos,1,3,1,1,12,11,4,6,2.15,3.25,3.40
DNK,2025-2026,2025-08-10,FC Copenhagen,Brondby,2,1,1,0,,,,,1.85,3.60,4.10
```
*(İkinci satırda 4 şut istatistiği bilinmediği için `,,,,,` şeklinde boş bırakılmıştır — bu tamamen geçerlidir.)*

---

## 4. Adım Adım Veri Ekleme Yöntemleri

### Yöntem A: Excel veya Metin Editörü + Terminal Komutu ile Ekleme (Toplu Giriş İçin Önerilir)

1. **`data/manual_matches.csv` dosyasını açın:**
   - Az sayıda maç ekleyecekseniz **Notepad** veya **VS Code** ile açmak en pratik yoldur.
   - Çok sayıda maç ekleyecekseniz **Microsoft Excel** veya **LibreOffice Calc** ile açabilirsiniz.
2. **Excel kullanırken dikkat edilecek 2 küçük nokta:**
   - **Tarih Biçimi (`match_date`):** Excel bazen tarihleri otomatik olarak `22.10.2023` biçimine çevirir. `match_date` sütununu seçip **Hücreleri Biçimlendir → İsteğe Uyarlanmış → `yyyy-aa-gg` (veya `yyyy-mm-dd`)** yapın ya da sütunu **Metin** olarak biçimlendirin. Sistem gün/ay karışıklığını önlemek için yalnızca `YYYY-MM-DD` kabul eder.
   - **Sezon Biçimi (`season`):** Excel `2025-2026` metnine dokunmaz; ancak `2025-26` yazarsanız takvim tarihi sanmaması için tam biçim olan `2025-2026` yazmanız önerilir.
   - **Türkçe Excel Uyumu:** Türkçe Excel dosyayı noktalı virgül (`;`) ayırıcıyla ve `1,85` virgüllü oranlarla kaydetse bile **aktarım aracımız bunu otomatik tanır ve sorunsuz okur!**
3. **Dosyayı kaydedin:** `CSV UTF-8 (Virgülle ayrılmış) (*.csv)` olarak `data/manual_matches.csv` üzerine kaydedin.
4. **Veritabanına aktarın (Terminal / PowerShell):**
   Proje klasöründe (`futbol-tahmin-modeli`) şu komutu çalıştırın:
   ```powershell
   .\.venv\Scripts\python.exe -m src.data_gaps --import
   ```
5. **Sonucu kontrol edin:**
   - Hatalı bir satır varsa terminalde **tam satır numarası ve Türkçe açıklamasıyla** listelenir (ör. `Satır 4: Geçersiz tarih biçimi '22.10.2023'. Tarih kesinlikle 'YYYY-MM-DD' biçiminde olmalıdır.`).
   - Geçerli olan tüm satırlar anında `source='manual'` etiketiyle `data/matches.db` içine kaydedilir. Aynı maçı (`league_code`, `match_date`, `home_team`, `away_team`) tekrar aktarırsanız çift kayıt oluşmaz; mevcut kayıt güvenle güncellenir.
6. **Güncel eksik raporunu görüntüleyin:**
   ```powershell
   .\.venv\Scripts\python.exe -m src.data_gaps --report
   ```

### Yöntem B: Streamlit Web Arayüzü Üzerinden Ekleme

1. Uygulamayı başlatın:
   ```powershell
   .\.venv\Scripts\streamlit.exe run app.py
   ```
2. Veritabanı / Veri Yönetimi sekmesindeki **Manuel Maç Ekleme** tablosunu (`st.data_editor`) veya **CSV Yükleme** alanını kullanarak maç satırlarını girin.
3. **Kaydet / İçe Aktar** düğmesine bastığınızda arka planda `import_manual_dataframe()` çalışır; tüm zorunlu alan ve mantık kontrollerini yaparak geçerli maçları doğrudan SQLite veritabanına yazar ve Elo güç puanlarını günceller.

---

## 5. Takım Adı Tutarlılığı İçin İpuçları

Elo modelinin bir takımın yeni eklenen maçlarını geçmiş yıllardaki maçlarıyla aynı kimlik altında birleştirebilmesi için veritabanındaki mevcut takım adlarını kullanmaya özen gösterin:

- **Türkiye (`T1`):** `Galatasaray`, `Fenerbahce`, `Besiktas`, `Trabzonspor`, `Buyuksehyr` (Başakşehir), `Goztep` (Göztepe), `Rizespor`, `Konyaspor`, `Alanyaspor`, `Samsunspor`, `Eyupspor`, `Kocaelispor`
- **Yunanistan (`G1`):** `Olympiakos`, `Panathinaikos`, `PAOK`, `AEK`, `Aris`
- **Danimarka (`DNK`):** `FC Copenhagen`, `Midtjylland`, `Brondby`, `Nordsjaelland`, `Aarhus`, `Silkeborg`
- **Polonya (`POL`):** `Legia`, `Lech Poznan`, `Rakow`, `Jagiellonia`, `Pogon Szczecin`
- **Norveç (`NOR`):** `Bodo/Glimt`, `Molde`, `Rosenborg`, `Brann`, `Viking`
- **İsviçre (`SWZ`) & Avusturya (`AUT`):** `Young Boys`, `Basel`, `Zurich`, `Servette`, `Lugano` | `Salzburg`, `Sturm Graz`, `SK Rapid`, `Austria Vienna`, `LASK`

> **Not:** Büyük/küçük harf farklarını (örneğin `galatasaray` → `Galatasaray`) aktarım aracı aynı lig içinde **otomatik olarak** veritabanındaki kanonik yazıma hizalar.

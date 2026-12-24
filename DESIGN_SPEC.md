# Futbol Tahmin Modeli — Tasarım & Arayüz Birleştirme Spesifikasyonu (`DESIGN_SPEC.md`)

Bu doküman, koyu spor-analitik tasarım sistemini (`.streamlit/config.toml` + `src/ui_theme.py`) ve `app.py` birleştirme aşamasında kullanılacak **6 sekmeli navigasyon mimarisini** tanımlar.

---

## 1. Görsel Kimlik ve Renk Paleti

- **Tema Stili:** Koyu Spor-Analitik (Opta / StatsBomb esintili, yüksek kontrastlı, uzun süre bakışta göz yormayan lacivert-slate zemin ve canlı saha yeşili vurgu).
- **Tipografi:** `Inter` (`latin-ext` destekli — `ğ, ş, ı, İ, ö, ü, ç` kusursuz) + sistem sans-serif yedeği, sayısal sütunlarda `tabular-nums`.
- **Streamlit Sürüm Uyumu:** Streamlit 1.68+ (`width="stretch"`, sıfır `use_container_width` uyarısı).

| Rol | Hex | Kullanım |
|---|---|---|
| Ana Zemin | `#0B1120` | Sayfa arka planı |
| Yan Panel | `#0D1526` | Sidebar arka planı |
| Kart Yüzeyi | `#111827` | KPI, olasılık ve bilgi kartları |
| Kenarlık | `#1E293B` | İnce kart / sekme / tablo sınırları |
| Birincil Vurgu (Ev / Galibiyet) | `#10B981` | Aktif sekme, `1` (Ev Sahibi), `G` rozeti |
| Beraberlik (X) | `#F59E0B` | `X` (Beraberlik) kartı, `B` form rozeti |
| İkincil Vurgu (Deplasman) | `#38BDF8` | `2` (Deplasman) kartı, ikinci grafik serisi |
| Mağlubiyet / Uyarı | `#F43F5E` | `M` form rozeti, negatif delta |
| Ana Metin / İkincil Metin | `#F1F5F9` / `#94A3B8` | Başlıklar / etiketler |

---

## 2. Sayfa İskeleti (Üst Alan + Yan Panel)

`app.py` açılışında her zaman şu sıra izlenir:

```python
import streamlit as st
from src.ui_theme import (
    build_probability_bar_fig,
    inject_custom_css,
    render_form_badges,
    render_hero,
    render_kpi_row,
    render_prob_cards,
    render_section_header,
    style_plotly_fig,
)

st.set_page_config(
    page_title="Futbol Tahmin Modeli",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_custom_css()

render_hero(
    title="⚽ Futbol Tahmin Modeli & Spor-Analitik Platformu",
    subtitle=(
        "2010'dan günümüze UEFA İlk 15 lig + Şampiyonlar Ligi, Avrupa Ligi, "
        "Konferans Ligi ve Dünya Kulüpler Kupası üzerinde çapraz lig Elo modeli."
    ),
    badges=[
        f"{matches_df['league_code'].nunique()} Lig & Turnuva",
        f"{len(matches_df):,} Maç",
        f"Son Maç: {matches_df['match_date'].max()}",
    ],
)

render_kpi_row([
    ("Toplam Maç", f"{len(matches_df):,}", f"+{intl_count:,} uluslararası" if include_intl else "Sadece yerel ligler"),
    ("Aktif Lig / Turnuva", f"{matches_df['league_code'].nunique()}", "UEFA İlk 15 + Kupalar"),
    ("Küresel Takım Havuzu", f"{len(ratings_df):,}", f"{intl_only_count} lig dışı kulüp dahil"),
    ("Backtest Doğruluk", f"%{metrics['accuracy'] * 100:.1f}", f"Brier {metrics['brier_score']:.3f} · LogLoss {metrics['log_loss']:.3f}"),
])
```

- **Yan Panel (`st.sidebar`):** Mevcut Elo model kontrolleri (`include_intl`, `k_factor`, `cl_mult`, `home_adv`, `draw_param`, `use_gd`) sade ve gruplanmış biçimde korunur.

---

## 3. Altı Sekmeli Navigasyon Planı

```python
tab_sim, tab_standings, tab_fixtures, tab_rank, tab_hist, tab_gaps = st.tabs([
    "🎯 Maç Simülatörü",
    "🏆 Puan Durumu",
    "📅 Fikstür & Sonuçlar",
    "📊 Takım Güçleri",
    "📈 Güç Gelişimi",
    "🧩 Eksik Veriler & Veri Girişi",
])
```

---

### Sekme 1: `🎯 Maç Simülatörü`
- **Amaç:** Ev sahibi & deplasman takımları için 1 / X / 2 maç olasılıkları, senaryo (+/- güç ayarı), tarafsız saha seçeneği ve **yaklaşan fikstürden tek tıkla hızlı maç seçimi**.
- **Yerleşim:**
  1. `render_section_header("Maç Simülatörü", "Yaklaşan fikstürden maç seçin veya herhangi iki kulübü çapraz lig senaryosunda karşılaştırın.")`
  2. Üstte daraltılabilir/kompakt **"Yaklaşan Fikstürden Hızlı Seç"** seçicisi (`get_upcoming_fixtures` varsa): seçildiğinde `home_league`, `home_team`, `away_league`, `away_team` (ve gerekirse `neutral`) değerlerini `st.session_state` üzerinden otomatik doldurur.
  3. İki sütunlu takım seçimi + senaryo kaydırıcıları (`home_adj`, `away_adj`) + tarafsız saha kutusu.
  4. `render_prob_cards(...)` ile yüksek kontrastlı 1 / X / 2 kartları, adil oranlar, güç farkı ve dağılım şeridi.
  5. `build_probability_bar_fig(...)` ile yatay yığılmış yüzde şeridi + dikey bar grafiği.
- **Çağrı Örneği:**
```python
with tab_sim:
    render_section_header(
        "Maç Olasılığı ve Senaryo Simülasyonu",
        "Yaklaşan fikstürden hızlıca seçim yapabilir veya iki takımın güç puanlarını senaryo bazlı ayarlayabilirsiniz.",
    )
    # ... hızlı fikstür seçici + takım/lig selectbox + probs hesaplaması ...
    render_prob_cards(
        home_team=home_team,
        away_team=away_team,
        probs=probs,
        home_rating=eff_home,
        away_rating=eff_away,
    )
    prob_fig = build_probability_bar_fig(home_team, away_team, probs)
    st.plotly_chart(prob_fig, width="stretch")
```

---

### Sekme 2: `🏆 Puan Durumu`
- **Amaç:** `src.standings.compute_standings` çıktısını lig ve sezon bazında yüksek okunurlukla sunmak.
- **Yerleşim:**
  1. `render_section_header("Lig Puan Durumu", "Sezon ve lig bazlı güncel sıralama, gol averajı ve son 5 maç formu.")`
  2. Yan yana 2 filtre: **Lig Seçimi** + **Sezon Seçimi** (en güncel sezon varsayılan).
  3. Üstte küçük `render_kpi_row` özeti (Lider, En Golcü, Toplam Oynanan Maç, Maç Başına Gol).
  4. Ana puan durumu tablosu (`st.dataframe(..., width="stretch", hide_index=True)`).
  5. Hemen yanında veya altında ilk 5 / seçili takımın son 5 maç formunu `render_form_badges(row["form_last5"])` ile renkli `G` / `B` / `M` rozetleri olarak gösteren kompakt "Form Şeridi" görünümü (veya HTML puan tablosu seçeneği).
- **Çağrı Örneği:**
```python
with tab_standings:
    render_section_header(
        "Puan Durumu",
        "Seçili lig ve sezonun güncel sıralaması, averaj dağılımı ve son 5 maç formu.",
    )
    # standings_df = compute_standings(matches_df, league_code=sel_league, season=sel_season)
    st.dataframe(standings_df, width="stretch", hide_index=True, height=520)

    # Öne çıkan takımların renkli form rozetleri
    cols = st.columns(min(4, len(standings_df)))
    for col, row in zip(cols, standings_df.head(4).itertuples(index=False)):
        with col:
            st.markdown(
                f"**{row.team_name}** ({row.points} P)<br>{render_form_badges(row.form_last5)}",
                unsafe_allow_html=True,
            )
```

---

### Sekme 3: `📅 Fikstür & Sonuçlar`
- **Amaç:** `get_upcoming_fixtures` (yaklaşan maçlar) ve `get_recent_results` (yakın geçmiş skorları) tek sekmede temiz iki alt görünümle sunmak.
- **Yerleşim:**
  1. `render_section_header("Fikstür & Sonuçlar", "Yaklaşan karşılaşmalar (model ön tahminiyle) ve son oynanan maç skorları.")`
  2. Üst filtre çubuğu: Lig/Turnuva filtresi + tarih aralığı (örn. 7 / 14 / 30 gün) + görünüm seçimi (`st.segmented_control` veya iki kolon: "Yaklaşan Maçlar" ve "Son Sonuçlar").
  3. Yaklaşan maç tablosunda Elo modeliyle otomatik hesaplanmış `%1 / %X / %2` tahmini sütunları; bir maç satırı seçildiğinde **"Simülatörde Aç"** kısayolu.
  4. Son sonuçlar tablosunda skor, tarih, turnuva ve sürpriz göstergesi.
- **Çağrı Örneği:**
```python
with tab_fixtures:
    render_section_header(
        "Fikstür & Sonuçlar",
        "Önümüzdeki maçların programını ve yakın dönem maç sonuçlarını takip edin.",
    )
    render_kpi_row([
        ("Yaklaşan Maç", f"{len(upcoming_df):,}", "Önümüzdeki fikstür"),
        ("Son Sonuçlar", f"{len(recent_df):,}", "Kayıtlı son maçlar"),
        ("Kapsanan Turnuva", f"{upcoming_df['league_code'].nunique() if not upcoming_df.empty else 0}", "Aktif fikstür"),
    ])
    col_up, col_res = st.columns(2)
    with col_up:
        st.markdown("#### 🗓️ Yaklaşan Maçlar")
        st.dataframe(upcoming_df, width="stretch", hide_index=True, height=460)
    with col_res:
        st.markdown("#### ✅ Son Sonuçlar")
        st.dataframe(recent_df, width="stretch", hide_index=True, height=460)
```

---

### Sekme 4: `📊 Takım Güçleri`
- **Amaç:** Küresel birleşik Elo sıralaması; **ligi olmayan 271 Avrupa/Dünya kupası kulübü varsayılan olarak açık** (`filter_choice = "ALL"`).
- **Yerleşim:**
  1. `render_section_header("Küresel Takım Güç Sıralaması", "Tüm yerel ligler ve uluslararası turnuvalarda en az 1 maça çıkmış kulüpler tek havuzda sıralanır.")`
  2. Filtre satırı:
     - Lig filtresi (varsayılan `"ALL"` — ligi olmayan 271 takım açık!)
     - Takım arama kutusu (`st.text_input`)
     - "Sadece son 1 yılda maçı olan takımlar" kutucuğu (`value=False` varsayılan)
  3. Üstte seçili filtre için kısa `render_kpi_row` (Listelenen Takım, En Yüksek Elo, Ortalama Elo, Ligi Olmayan Kulüp Sayısı).
  4. Zenginleştirilmiş `st.dataframe(..., width="stretch", height=540)` ve seçili/ilk 3 takım için `render_form_badges`.
- **Çağrı Örneği:**
```python
with tab_rank:
    render_section_header(
        "Küresel Takım Güç Sıralaması",
        "UEFA İlk 15 ligi + yedek ligler + ligi olmayan uluslararası kulüpler varsayılan olarak birlikte listelenir.",
    )
    # varsayılan filter_choice="ALL" (271 lig dışı takım dahil)
    render_kpi_row([
        ("Listelenen Kulüp", f"{len(view):,}", "Küresel havuz"),
        ("Zirvedeki Takım", str(view.iloc[0]["team_name"]) if not view.empty else "—", f"Elo: {view.iloc[0]['rating']:.1f}" if not view.empty else None),
        ("Ortalama Güç", f"{view['rating'].mean():.1f}" if not view.empty else "—", "Filtre ortalaması"),
    ])
    st.dataframe(display_view, width="stretch", height=540)
```

---

### Sekme 5: `📈 Güç Gelişimi`
- **Amaç:** Takımların 2010–günümüz Elo zaman serilerini karşılaştırmalı incelemek.
- **Yerleşim:**
  1. `render_section_header("Zaman İçinde Takım Gücü Gelişimi", "Aynı veya farklı liglerden kulüplerin tarihsel Elo eğrilerini karşılaştırın.")`
  2. Lig seçici (veya "Tüm Havuzdan Seç" seçeneği) + çoklu takım seçimi (`st.multiselect`) + tarih aralığı filtresi.
  3. `px.line(...)` grafiği mutlaka `style_plotly_fig(line_fig, height=460)` ile koyu spor-analitik temaya uyarlanır; 1500 baz çizgisi ince kesikli referans hattı olarak eklenebilir (`line_fig.add_hline(y=1500, line_dash="dot", line_color="#475569")`).
- **Çağrı Örneği:**
```python
with tab_hist:
    render_section_header(
        "Zaman İçinde Takım Gücü Gelişimi",
        "2010'dan günümüze maç bazlı birleşik Elo değişimi.",
    )
    if selected_teams:
        line_fig = px.line(
            sub,
            x="match_date",
            y="rating",
            color="team_name",
            labels={"match_date": "Tarih", "rating": "Takım Gücü (Elo)", "team_name": "Takım"},
        )
        line_fig.add_hline(y=1500, line_dash="dot", line_color="#475569", annotation_text="Baz 1500")
        style_plotly_fig(line_fig, height=460)
        st.plotly_chart(line_fig, width="stretch")
```

---

### Sekme 6: `🧩 Eksik Veriler & Veri Girişi`
- **Amaç:** `src.data_gaps` ile veri boşluklarını raporlamak, veritabanı + backtest özetini göstermek ve kullanıcının doğrudan arayüzden eksik maç ekleyip `manual_matches.csv` dosyasını yönetmesini sağlamak.
- **Yerleşim:**
  1. `render_section_header("Eksik Veriler & Manuel Veri Girişi", "Lig/sezon bazlı eksik maç tespiti, canlı veri girişi ve CSV içe/dışa aktarım.")`
  2. Üstte `render_kpi_row` (Eksik Sezon/Lig Sayısı, Manuel Eklenen Maç, Backtest Doğruluğu, Brier Skoru).
  3. **Bölüm A — Eksik Veri Raporu (`src.data_gaps`):** Hangi ligde/sezonda kaç maç eksik olduğunu gösteren tablo + `get_db_summary()` tablosu.
  4. **Bölüm B — Doğrudan Maç Ekleme (`st.data_editor`):** `num_rows="dynamic"` ile tarih, lig kodu, ev sahibi, deplasman, ev golü, deplasman golü girişi ve **"Veritabanına Kaydet"** butonu.
  5. **Bölüm C — `manual_matches.csv` İçe/Dışa Aktarım:** `st.file_uploader` ile CSV yükleme + `st.download_button` ile şablon / mevcut manuel maçları indirme.
- **Çağrı Örneği:**
```python
with tab_gaps:
    render_section_header(
        "Eksik Veriler & Veri Girişi",
        "Veri boşluklarını inceleyin, doğrudan tablo üzerinden maç ekleyin veya manual_matches.csv ile toplu aktarın.",
    )
    render_kpi_row([
        ("Tespit Edilen Boşluk", f"{len(gaps_df):,}", "Lig / sezon kontrolü"),
        ("Manuel Maçlar", f"{len(manual_df):,}", "manual_matches.csv"),
        ("Backtest Doğruluk", f"%{metrics['accuracy'] * 100:.2f}" if metrics else "—", f"LogLoss: {metrics['log_loss']:.4f}" if metrics else None),
    ])

    st.markdown("#### 🔍 Eksik Veri Raporu")
    st.dataframe(gaps_df, width="stretch", hide_index=True)

    st.markdown("#### ✍️ Doğrudan Maç Ekle (`st.data_editor`)")
    edited_df = st.data_editor(
        manual_template_df,
        num_rows="dynamic",
        width="stretch",
        key="manual_matches_editor",
    )

    c_up, c_dl = st.columns(2)
    with c_up:
        uploaded = st.file_uploader("manual_matches.csv Yükle", type=["csv"])
    with c_dl:
        st.download_button(
            "manual_matches.csv İndir",
            data=edited_df.to_csv(index=False).encode("utf-8"),
            file_name="manual_matches.csv",
            mime="text/csv",
            width="stretch",
        )
```

---

## 4. `src/ui_theme.py` Hızlı API Özeti

| Fonksiyon / Sabit | İmzası | Açıklama |
|---|---|---|
| `PALETTE` | `dict[str, str]` | Tüm koyu spor-analitik tema renk kodları |
| `CHART_COLORS` | `list[str]` | Çoklu seri Plotly grafikleri için 8 renkli palet |
| `inject_custom_css` | `() -> None` | Global CSS, tipografi, kartlar, tablar, form rozetleri |
| `render_hero` | `(title, subtitle, badges=None) -> None` | Üst başlık banner'ı ve özet pill rozetleri |
| `render_kpi_row` | `(items: Sequence[tuple[str, str, str \| None]]) -> None` | Duyarlı KPI kart satırı |
| `render_form_badges` | `(form_str: str \| None) -> str` | `"GMBGG"` → renkli HTML rozet string'i |
| `render_prob_cards` | `(home_team, away_team, probs, home_rating, away_rating) -> None` | 1 / X / 2 kartları + adil oran + dağılım çubuğu |
| `style_plotly_fig` | `(fig: go.Figure, height: int = 360) -> go.Figure` | Tutarlı koyu Plotly stili uygular |
| `build_probability_bar_fig` | `(home_team, away_team, probs) -> go.Figure` | Yatay %100 yığılmış şerit + 3 sütunlu bar grafiği |
| `render_section_header` | `(title: str, description: str \| None = None) -> None` | Sol aksanlı bölüm başlığı ve açıklaması |

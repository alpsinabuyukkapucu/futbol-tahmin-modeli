"""Futbol Tahmin Modeli — Özel Geometrik SVG İkon Kütüphanesi.

Standart emojiler yerine Maç Gecesi Neon tasarım diline (keskin dikdörtgen +
yumuşak köşe geçişi) uyumlu, sıfır dış bağımlılıklı vektörel SVG ikonlar üretir.
"""

from __future__ import annotations

from urllib.parse import quote

# 24x24 viewBox geometrik çizgi ikonları (keskin hatlar + mikro yumuşak köşeler)
_ICON_PATHS: dict[str, str] = {
    # Ana Sayfa / Keşfet: geometrik 4'lü ızgara / pusula
    "home": (
        '<rect x="3.5" y="3.5" width="7" height="7" rx="1.2" />'
        '<rect x="13.5" y="3.5" width="7" height="7" rx="1.2" />'
        '<rect x="3.5" y="13.5" width="7" height="7" rx="1.2" />'
        '<rect x="13.5" y="13.5" width="7" height="7" rx="1.2" />'
    ),
    # Marka logosu: stadyum sahası + santra halkası
    "brand_pitch": (
        '<rect x="2.5" y="4.5" width="19" height="15" rx="1.8" />'
        '<line x1="12" y1="4.5" x2="12" y2="19.5" />'
        '<circle cx="12" cy="12" r="2.8" />'
        '<path d="M2.5 8.5h3v7h-3M21.5 8.5h-3v7h3" />'
    ),
    # Maç Merkezi: hedef / karşılaşma radarı
    "match_center": (
        '<rect x="3" y="4" width="18" height="16" rx="2" />'
        '<line x1="12" y1="4" x2="12" y2="20" />'
        '<circle cx="12" cy="12" r="2.5" />'
        '<path d="M3 9h2.5v6H3M21 9h-2.5v6H21" />'
    ),
    # Ligler & Sezon: geometrik kupa
    "leagues": (
        '<path d="M7 4h10v5a5 5 0 0 1-10 0V4z" />'
        '<path d="M7 6H4v2.5A2.5 2.5 0 0 0 6.5 11H7" />'
        '<path d="M17 6h3v2.5A2.5 2.5 0 0 1 17.5 11H17" />'
        '<line x1="12" y1="14" x2="12" y2="18.5" />'
        '<path d="M8.5 19.5h7" />'
    ),
    # Güç Analizi: yumuşak yükselen eğri + eksen
    "power": (
        '<path d="M3.5 19.5h17" />'
        '<path d="M4.5 16.5C7 14 8.5 10.5 11 11.5s3.5-5 8.5-7" />'
        '<circle cx="19.5" cy="4.5" r="1.4" fill="currentColor" stroke="none" />'
    ),
    # Veri Yönetimi: katmanlı veritabanı blokları
    "data": (
        '<rect x="4" y="4" width="16" height="4.5" rx="1.2" />'
        '<rect x="4" y="10" width="16" height="4.5" rx="1.2" />'
        '<rect x="4" y="16" width="16" height="4.5" rx="1.2" />'
        '<circle cx="7.5" cy="6.25" r="0.8" fill="currentColor" stroke="none" />'
        '<circle cx="7.5" cy="12.25" r="0.8" fill="currentColor" stroke="none" />'
        '<circle cx="7.5" cy="18.25" r="0.8" fill="currentColor" stroke="none" />'
    ),
    # Ayarlar / Model Parametreleri
    "sliders": (
        '<line x1="4" y1="7" x2="20" y2="7" />'
        '<line x1="4" y1="12" x2="20" y2="12" />'
        '<line x1="4" y1="17" x2="20" y2="17" />'
        '<rect x="7" y="5" width="3" height="4" rx="0.8" fill="#0A0D16" />'
        '<rect x="14" y="10" width="3" height="4" rx="0.8" fill="#0A0D16" />'
        '<rect x="9" y="15" width="3" height="4" rx="0.8" fill="#0A0D16" />'
    ),
    # Hızlı / Canlı Simülasyon
    "bolt": (
        '<polygon points="13 2.5 4.5 13.5 11.5 13.5 10.5 21.5 19.5 10.5 12.5 10.5 13 2.5" />'
    ),
    # Fikstür Takvimi
    "calendar": (
        '<rect x="3.5" y="5" width="17" height="15.5" rx="1.8" />'
        '<line x1="3.5" y1="9.5" x2="20.5" y2="9.5" />'
        '<line x1="8" y1="3" x2="8" y2="6.5" />'
        '<line x1="16" y1="3" x2="16" y2="6.5" />'
    ),
    # Sonuçlar / Onay
    "results": (
        '<rect x="3.5" y="3.5" width="17" height="17" rx="2" />'
        '<polyline points="8 12.2 10.8 15 16.5 9.2" />'
    ),
    # Yumuşak Grafik
    "chart": (
        '<path d="M3.5 19.5h17" />'
        '<path d="M3.5 4.5v15" />'
        '<path d="M5.5 16c2.5-6 5-7 7.5-3s4.5-6 6.5-7.5" />'
    ),
    # Tablo / Puan Durumu
    "table": (
        '<rect x="3.5" y="4" width="17" height="16" rx="1.8" />'
        '<line x1="3.5" y1="9" x2="20.5" y2="9" />'
        '<line x1="3.5" y1="14.5" x2="20.5" y2="14.5" />'
        '<line x1="9" y1="9" x2="9" y2="20" />'
    ),
    # Monte Carlo / Olasılık
    "sim": (
        '<rect x="4" y="4" width="16" height="16" rx="2" />'
        '<circle cx="8.5" cy="8.5" r="1.2" fill="currentColor" stroke="none" />'
        '<circle cx="15.5" cy="8.5" r="1.2" fill="currentColor" stroke="none" />'
        '<circle cx="12" cy="12" r="1.2" fill="currentColor" stroke="none" />'
        '<circle cx="8.5" cy="15.5" r="1.2" fill="currentColor" stroke="none" />'
        '<circle cx="15.5" cy="15.5" r="1.2" fill="currentColor" stroke="none" />'
    ),
    # Form Şeridi / Nabız
    "form": (
        '<polyline points="3 12 7 12 9.5 6 13.5 18 16.5 10 19 12 21 12" />'
    ),
    # Yükle
    "upload": (
        '<path d="M12 15V4.5" />'
        '<polyline points="7.5 9 12 4.5 16.5 9" />'
        '<path d="M4 16.5v2.5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-2.5" />'
    ),
    # İndir
    "download": (
        '<path d="M12 4.5V15" />'
        '<polyline points="7.5 10.5 12 15 16.5 10.5" />'
        '<path d="M4 16.5v2.5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-2.5" />'
    ),
    # Arama / Rapor
    "search": (
        '<circle cx="10.8" cy="10.8" r="6.3" />'
        '<line x1="15.6" y1="15.6" x2="20.5" y2="20.5" />'
    ),
    # Kalkan / Kural
    "shield": (
        '<path d="M12 3l7.5 3v5.5c0 4.8-3.2 8.2-7.5 9.5-4.3-1.3-7.5-4.7-7.5-9.5V6L12 3z" />'
    ),
    # Düzenle / Veri Girişi
    "edit": (
        '<path d="M4 20h4.2L19.5 8.7 15.3 4.5 4 15.8V20z" />'
        '<line x1="13" y1="6.8" x2="17.2" y2="11" />'
    ),
}


def icon_svg(
    name: str,
    size: int = 18,
    color: str = "currentColor",
    stroke_width: float = 1.85,
) -> str:
    """Belirtilen isimdeki özel vektörel SVG ikonunu inline HTML olarak döndürür."""
    body = _ICON_PATHS.get(name, _ICON_PATHS["match_center"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{stroke_width}" '
        f'stroke-linecap="square" stroke-linejoin="round" '
        f'style="display:inline-block;vertical-align:middle;flex-shrink:0;">'
        f"{body}</svg>"
    )


def icon_data_uri(name: str, color: str = "#94A3B8", stroke_width: float = 1.9) -> str:
    """CSS `background-image: url(...)` içinde kullanılmak üzere SVG data URI döndürür."""
    body = _ICON_PATHS.get(name, _ICON_PATHS["match_center"]).replace("currentColor", color)
    raw = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="{stroke_width}" '
        f'stroke-linecap="square" stroke-linejoin="round">{body}</svg>'
    )
    return f"data:image/svg+xml,{quote(raw, safe='')}"

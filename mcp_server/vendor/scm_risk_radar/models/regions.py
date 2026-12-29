"""17 provincial education office (시도교육청) region mappings and KMA LCC grid converter."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class RegionProfile:
    office_code: str
    office_name: str
    region_hub: str
    nx: int
    ny: int
    kamis_country_code: str  # "" indicates national wholesale average in KAMIS


# 17 NEIS 시도교육청 공식 코드 ↔ 기상청 5km 격자(nx, ny) ↔ KAMIS 도매 권역코드
OFFICE_REGIONS: dict[str, RegionProfile] = {
    "B10": RegionProfile("B10", "서울특별시교육청", "서울(가락시장·도심권)", 60, 127, "1101"),
    "C10": RegionProfile("C10", "부산광역시교육청", "부산(엄궁·반여권)", 98, 76, "2100"),
    "D10": RegionProfile("D10", "대구광역시교육청", "대구(북부도매권)", 89, 90, "2200"),
    "E10": RegionProfile("E10", "인천광역시교육청", "인천(구월·삼산권)", 55, 124, ""),
    "F10": RegionProfile("F10", "광주광역시교육청", "광주(각화·서부권)", 58, 74, "2401"),
    "G10": RegionProfile("G10", "대전광역시교육청", "대전(오정·노은권)", 67, 100, "2501"),
    "H10": RegionProfile("H10", "울산광역시교육청", "울산(농수산물도매권)", 102, 84, ""),
    "I10": RegionProfile("I10", "세종특별자치시교육청", "세종(도담·중부권)", 66, 103, ""),
    "J10": RegionProfile("J10", "경기도교육청", "경기(수원·수도권남부)", 60, 121, ""),
    "K10": RegionProfile("K10", "강원특별자치도교육청", "강원(춘천·영서권)", 73, 134, ""),
    "M10": RegionProfile("M10", "충청북도교육청", "충북(청주권)", 69, 107, ""),
    "N10": RegionProfile("N10", "충청남도교육청", "충남(홍성·내포권)", 55, 106, ""),
    "P10": RegionProfile("P10", "전북특별자치도교육청", "전북(전주권)", 63, 89, ""),
    "Q10": RegionProfile("Q10", "전라남도교육청", "전남(무안·서남권)", 50, 67, ""),
    "R10": RegionProfile("R10", "경상북도교육청", "경북(안동·북부권)", 91, 106, ""),
    "S10": RegionProfile("S10", "경상남도교육청", "경남(창원권)", 90, 77, ""),
    "T10": RegionProfile("T10", "제주특별자치도교육청", "제주(제주시권)", 52, 38, ""),
}

# Official KMA Lambert Conformal Conic (LCC) projection parameters
_KMA_RE = 6371.00877  # Earth radius (km)
_KMA_GRID = 5.0       # Grid spacing (km)
_KMA_SLAT1 = 30.0     # Projection standard parallel 1 (deg)
_KMA_SLAT2 = 60.0     # Projection standard parallel 2 (deg)
_KMA_OLON = 126.0     # Origin longitude (deg)
_KMA_OLAT = 38.0      # Origin latitude (deg)
_KMA_XO = 43.0        # Origin X coordinate (grid)
_KMA_YO = 136.0       # Origin Y coordinate (grid)

KMA_NX_MIN, KMA_NX_MAX = 1, 149
KMA_NY_MIN, KMA_NY_MAX = 1, 253


def validate_kma_grid(nx: int, ny: int) -> tuple[int, int]:
    """Validate that (nx, ny) falls inside the official KMA 149x253 grid."""
    if not (KMA_NX_MIN <= nx <= KMA_NX_MAX and KMA_NY_MIN <= ny <= KMA_NY_MAX):
        raise ValueError(
            f"KMA grid ({nx}, {ny}) out of bounds: nx in [{KMA_NX_MIN}, {KMA_NX_MAX}], "
            f"ny in [{KMA_NY_MIN}, {KMA_NY_MAX}]."
        )
    return nx, ny


def latlon_to_kma_grid(lat: float, lon: float) -> tuple[int, int]:
    """Convert WGS84 latitude/longitude to KMA 5km DFS grid (nx, ny)."""
    deg_to_rad = math.pi / 180.0
    re = _KMA_RE / _KMA_GRID
    slat1 = _KMA_SLAT1 * deg_to_rad
    slat2 = _KMA_SLAT2 * deg_to_rad
    olon = _KMA_OLON * deg_to_rad
    olat = _KMA_OLAT * deg_to_rad

    sn = math.tan(math.pi * 0.25 + slat2 * 0.5) / math.tan(math.pi * 0.25 + slat1 * 0.5)
    sn = math.log(math.cos(slat1) / math.cos(slat2)) / math.log(sn)
    sf = math.tan(math.pi * 0.25 + slat1 * 0.5)
    sf = (sf**sn) * math.cos(slat1) / sn
    ro = math.tan(math.pi * 0.25 + olat * 0.5)
    ro = re * sf / (ro**sn)

    ra = math.tan(math.pi * 0.25 + lat * deg_to_rad * 0.5)
    ra = re * sf / (ra**sn)
    theta = lon * deg_to_rad - olon
    if theta > math.pi:
        theta -= 2.0 * math.pi
    if theta < -math.pi:
        theta += 2.0 * math.pi
    theta *= sn

    nx = int(math.floor(ra * math.sin(theta) + _KMA_XO + 0.5))
    ny = int(math.floor(ro - ra * math.cos(theta) + _KMA_YO + 0.5))
    return validate_kma_grid(nx, ny)


def get_region_profile(office_code: str) -> RegionProfile:
    """Look up a region profile by NEIS 시도교육청 code (case-insensitive)."""
    normalized = str(office_code or "").strip().upper()
    if normalized not in OFFICE_REGIONS:
        supported = ", ".join(sorted(OFFICE_REGIONS))
        raise ValueError(f"Unknown office_code {office_code!r}. Supported codes: {supported}")
    return OFFICE_REGIONS[normalized]

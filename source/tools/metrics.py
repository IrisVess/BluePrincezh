"""Shared typography & font-metric constants for Blue Prince ZH tools and regression tests.

Single source of truth for NotoSansJP-Medium default line-height (NOTO_LH):
- TTF exact hhea / OS/2 Win metric of NotoSansJP-Medium.ttf:
    unitsPerEm = 1000, ascent = 1160, descent = -288, lineGap = 0
    => (1160 - (-288) + 0) / 1000 = 1.4480 em
- Empirically confirmed on 5 paired 2560x1440 in-game EN/ZH screenshots (2026-12-10):
    * DS Vol.4 P10 left-top  (1820modern SDF, ls=+35.02, scale=1.15): 1.4427 em
    * DS Vol.4 P10 left-bot  (1820modern SDF, ls=+35.02, scale=1.15): 1.4357 em
    * DS Vol.4 P11 right-bot (1820modern SDF, ls=+40.96, scale=1.15): 1.4512 em
    * DIARY P3 left          (Hand Script,    ls=-27.61, scale=1.00): 1.4382 em
    * DIARY P6 left          (Hand Script,    ls=-27.61, scale=1.00): 1.4370 em
    5-point mean = 1.4410 +/- 0.006 em (< 0.5% delta vs TTF 1.4480 em).
"""

NOTO_LH = 1.448

# BluePrinceJP.dll.orig auto-wraps Chinese text in <size=80%> when no leading <size=...> tag is present.
BPJP_AUTO_SCALE = 0.80

# Empirical layout coefficient used ONLY by v14_book_layout.py (frozen to v18 159-screenshot visual truth).
# NOT physical line-height (which is NOTO_LH = 1.448); modifying LAYOUT_LH changes book/letter auto-sizing
# across 40 documents and requires a full in-game screenshot re-acceptance pass.
LAYOUT_LH = 1.24

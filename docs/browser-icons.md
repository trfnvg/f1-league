# Browser icons

Browser icons share `site_icons.html` across the public layout and the admin
layout. The Trajectory icon uses a versioned filename (`fastlap-tab-v5.ico`) and a
content-hashed static URL in production to avoid reusing previously cached icon
addresses. It contains 16, 32 and 48 px images. PNG alternatives remain generated,
but are not competing tab-icon declarations. An ICO fallback is still available
at the public `/favicon.ico` route. Previously that
standard path returned 404, and admin pages had no explicit brand icon links.
The route supports GET/HEAD, returns `image/x-icon`, and caches publicly for one
hour. The two track lines are shared with the header mark. The favicon SVG uses
a charcoal tile and is the source for generated assets. Regenerate PNG/ICO/Apple assets
with `python scripts/build_brand_icons.py` in the development environment.

The admin template override is in the project-level `templates` directory and
extends Django's original admin template to preserve its branding and behavior.

Validation covers public and admin icon links and the binary root icon.
See `league/test_brand.py` and `tests/brand_browser.py`.

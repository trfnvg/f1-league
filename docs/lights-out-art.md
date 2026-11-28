# «Огни погасли»: панорамы Яс-Марины

Каталог: `league/static/league/images/lights-out/`. Игра загружает одну из двух самостоятельных пиксельных панорам через `picture`: `retro-wide-apxgp.webp` (1672 × 941) на широких экранах и `retro-portrait-apxgp.webp` (941 × 1672) на вертикальных. `retro-cover-apxgp.webp` — превью для каталога. Графика создана и отредактирована встроенным ImageGen, экспортирована в WebP.

Актёры рисуются в `lights-out-scene.js` поверх неподвижной панорамы. Координаты заданы в виртуальных кадрах 480 × 270 и 270 × 480; при смене ракурса нужно заново привязать ряды зрителей, координаты механиков и передний край ограждения. CSS позиционирует панораму и слой спрайтов как единый кадр. Актёры и облака останавливаются на время старта и при системном ограничении движения. Ночная экспозиция не влияет на светофор.

## Ливрея APXGP

Референсы от Formula 1: [ливрея болида](https://www.formula1.com/en/latest/article/f1-explains-how-f1-the-movie-was-made-with-director-joseph-kosinski.2uaPicSZRTDSK1GoLMLBQ7) и [костюмы от Джулиана Дэя](https://www.formula1.com/en/latest/article/how-apxgp-was-brought-to-life-inside-the-rapid-creation-of-f1-the-movies.73ZVNOiyddgPL7jtNhX6Jq).

> Use case: precise-object-edit. Image 1 is the game background edit target. Recolor and restyle ONLY the first-person player's foreground open-wheel race car and driver's race suit as Sonny Hayes's APXGP from the Brad Pitt F1 film. Black/graphite carbon fiber cockpit and nose, rich metallic champagne gold side panels and thin gold lines, black and gold mirror housings. No turquoise or scarlet paint anywhere on the player's car. Small race number “7” on upper nose if legible, no sponsor wordmarks. Driver's visible sleeves and legs in pale ivory/white Nomex with dark graphite panels and golden piping, black racing gloves with ivory knuckles and narrow gold cuffs. Same hands, same position, same cockpit/wheel/yoke shape, same first-person perspective: do not show driver's face, helmet, or insert a driver from outside. Change absolutely nothing else: preserve exact camera, horizon, composition, canvas aspect ratio and boundaries; pixels of track, painted turquoise stripes beside track, grandstand, sunset sky, hotel, garages and pit fence should stay exactly as supplied. The game overlays animated sprites registered to those coordinates. Match same sharp 32-bit arcade pixel art and dithered clusters. Do not add UI, panel, vignette, blur, borders or watermarks. Output entire image.

Для каждого ракурса использовалась соответствующая исходная панорама и окончание “Wide 16:9” либо “Vertical 9:16”.

## Промпты для исходных ретро-панорам

> Use case: stylized-concept. Asset: actual background of a playable browser start reaction arcade, full-bleed edge to edge. Draw a warm, handcrafted late-1990s 32-bit console pixel-art racing game screenshot with clearly visible square pixel clusters at imagined 480 pixel framebuffer, crisp edges, dithered shades, exquisite hand placed pixel patterns, a tight jewel-tone palette. TRULY pixel art, not vector, not painting, not photo. Driver-eye first person looking directly along the Yas Marina start-finish straight from on the starting grid, huge beautiful cyan-and-deep-navy formula cockpit with orange-red accents, black tires, hands on wheel in bottom quarter. Perspective lines all aim near central horizon at 53% image height. Left richly populated terraced grandstand, cream scalloped canopy high above, rows of tiny individually readable pixel-art spectators wearing coral/mint/gold/cream; ONLY people, no flags. Right open colorful pit garages with warm amber windows, tires, illuminated timing monitors, mechanics at the doors, and a distinct horizontal low concrete wall with see-through metal safety mesh between pit lane and race track. Turquoise painted strips beside the track, violet hotel lattice near the horizon under marmalade-and-peach dusk sky, golden clouds, deep aubergine shadows. No painted sun disc because it will be animated. No text, UI, logo, start lights or overlay. Full-width, no border. Colorful and nostalgic!

Для ПК: “Wide landscape 16:9. Crowds and pit doors visible well inside the outer 15% for viewport cropping.”

Для телефона: “True vertical 9:16 composition for phones. Grandstand and pit boxes angle dramatically in toward the center, with readable fans and mechanics visible within the inner 80% width. Leave enough sky for starting lights above the horizon.”

## Архив предыдущей фотореалистичной версии

| Ракурс | Оригинал для веба | Версия повышенного разрешения |
| --- | --- | --- |
| Широкий | `grid-wide.webp` (1672 × 941) | `grid-wide-hd.webp` (3840 × 2160) |
| Портретный | `grid-portrait.webp` (941 × 1672) | `grid-portrait-hd.webp` (1440 × 2560) |

`grid-cover.webp` — отдельное превью 640 × 360 для каталога. Исходная графика создана встроенным ImageGen; HD-версии экспортированы с офлайн-суперразрешением (subpixel CNN), не генерируются во время игры.

## Промпты для панорам

Общий промпт:

> Use case: photorealistic-natural. Project asset: entirely new photoreal cinematic front-row F1 driver-eye still at Yas Marina Abu Dhabi, one coherent exposure with razor sharp authentic detail. View straight down start finish straight, symmetrical vanishing point around x=.50, y=.51. Lower quarter shows black satin carbon fibre open-wheel cockpit, recognizable front tyres, gloved hands and steering wheel seen from driver view. Left: packed multi-tier main grandstand under iconic white canopy, distinct tiny spectators, absolutely NO FLAGS, poles with cloth, or banners. Right: open garage bays with helmeted team mechanics and trolley tyres, separated from racing surface by a clearly visible continuous low concrete pit wall topped by metal wire safety fencing receding to vanishing point; mechanics behind this fence, never on circuit. Soft apricot dusk, silver-blue ambient shadows, cool electric strip lights in garages and grandstand, tiny warm practical lights. Leave upper middle sky reasonably open for real interactive lights overlay; no traffic lights, no digital panels, no HUD, absolutely no baked solar disc or lens flare (we animate the sun), no lettering or watermark. Extraordinary tactile surfaces, grounded natural human proportions.

Окончание для ПК: “Native high resolution 3840x2160 16:9 landscape desktop matte.”

Окончание для телефона: “Native high resolution 2160x3840 9:16 vertical phone composition, wide angle shows both grandstand AND nearby garages and fence inside portrait, steering wheel falls near bottom.”

При замене ракурса заново привязать области людей в `lights-out-scene.js` и зоны неба и освещения в `lights-out.css`. Анимация использует пиксели самой панорамы. Ночная экспозиция применяется только к сцене, не к игровому светофору.

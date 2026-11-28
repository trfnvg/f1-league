# «Гаснут огни»: панорамы Яс-Марины

Игра доступна для назначения в «Управление аркадами», но по умолчанию не добавляется в постоянную библиотеку. Тестовый запуск не создаёт серверных попыток. В зачёте сервер выдаёт отдельную попытку и случайную паузу, проверяет владельца, дедлайн, окно попытки и повторное сохранение. Время реакции измеряет браузер, поэтому серверная запись сама по себе не гарантирует защиту от макросов или одинаковую аппаратную задержку. На первом месте самое короткое время; при равенстве — кто показал его раньше.

Каталог: `league/static/league/images/lights-out/`. Игра загружает одну из двух самостоятельных пиксельных панорам через `picture`: `grand-prix-wide.webp` (1672 × 941) на широких экранах и `grand-prix-portrait.webp` (1051 × 1496) на вертикальных. `grand-prix-cover.webp` — превью для каталога. Графика создана встроенным ImageGen и экспортирована в WebP.

Спрайты зрителей и приборы боксов рисуются в `lights-out-scene.js` поверх неподвижной панорамы. Координаты заданы в виртуальных кадрах 480 × 270 и 336 × 480; при смене ракурса их нужно привязать к новым рядам и мониторам. Механики остаются частью панорамы за сеткой, а анимированных тележек нет. Движение останавливается на время отсчёта и при системном ограничении движения. Ночная экспозиция не влияет на светофор.

## Промпт для текущих панорам

> Use case: stylized-concept. A complete premium 32-bit arcade game pixel art scene of the Yas Marina Formula pit straight at blue hour. Physically accurate scale and perspective are the point. First-person onboard in low carbon black and champagne gold APXGP car #7 with ivory racing gloves, black steering wheel and golden mirrors in the bottom quarter. The camera looks down the middle of a very broad open 16-metre-wide Grand Prix main straight: enough space for six two-metre race cars side by side, two separated staggered columns of proper starting grid white boxes, white start line, broad asphalt stretching to the horizon, long low walls, painted edge lines, subtle tire marks. The edges of the track reach the left and right edges of the frame well above the cockpit. Left grandstand far back from the track behind runoff and a fence, full of tiny correctly proportioned seated spectators ONLY, grouped naturally in subdued Ferrari red, McLaren papaya, navy Red Bull and Mercedes gray team apparel. No foreground people, no close-up faces, no one that looks larger than their seat or a normal human next to the architecture. Right pit garages are recessed beyond an apron and low transparent wire mesh pit wall, crew are a few small correctly scaled distant stationary people, with tire stacks and timing monitors. No carts or trolleys, no flags or waving props. The illuminated Yas hotel lattice sits far at the central horizon. Restrained blue-black graphite, amber garage light and off-white lines, elegant slightly dark retro illustration with crisply defined pixel clusters. Same scale and coherent ground plane across the whole scene. No UI, no start lights, no painted sun disc, no cloud effects, no additional text.

ПК: “Wide 16:9 landscape, centered starting-straight perspective, horizons around 46% down canvas, keep road very broad with stands on periphery.”

Телефон: “Portrait 9:16 composition, centered horizon around 48% down canvas. Keep the straight dominant and very broad, reach image sides by 68% height. Fit the peripheral grandstands and pits farther back, not close to camera; leave upper third sky, cockpit only in bottom quarter.”

## Предыдущий вариант — Blue Hour

> Use case: stylized-concept. A premium late-1990s 32-bit racing arcade game background, crisp hand-placed square pixel clusters and selective dithering, not a real photo, not vector. First-person seated in black carbon and brushed champagne-gold APXGP Formula cockpit #7, ivory racing suit sleeves and gloves, detailed wheel with dash at bottom. Looking down the Yas Marina main straight at blue hour, distant recognizable purple-indigo quietly lit Yas hotel lattice. Race track is charcoal, with fine grid markings, rubbered racing line, muted teal edge and white finish line, no cars on track. On the right warm floodlit open pit boxes, bodywork, tire stacks, mechanic headsets, live timing panels; a continuous low concrete barrier with open wire mesh visibly separates them from the track. Left prominent close grandstand with naturally varied spectators facing the grid, people sitting on different rows with genuinely different faces, ages, builds, heights, and resting poses. In the nearest rows show distinct fans wearing scarlet Ferrari caps with tiny yellow shield patches, papaya McLaren jackets with tiny black shoulder logos, dark navy Red Bull caps with red/yellow embroidery and black/silver Mercedes shirts with restrained turquoise trim. Team apparel is visible but only small selective color accents, not splashes of vivid primary colors all over. Hands down or resting on rail, no objects waved, no banners, no flags. Warm floodlights against very deep ink blue and graphite; hints of dusk copper at horizon, subtle warm reflections on satin carbon, low saturation, elegant. No cloud overlays, no painted sun disc, no HUD or typography other than number 7 and little team embroidery, no starting lights, no watermark. Full bleed. Keep track vanishing point horizontally centered.

ПК: “Wide 16:9 composition with the closest spectators roughly within leftmost 20% and boxes within rightmost 20%, both remain visible in centered 16:10 crop. Vanishing point at ~49% height, cockpit starts at 60%, deep indigo sky at top.”

Телефон: “9:16 portrait, 28mm camera feel, show the left grandstand AND right boxes within 12–88% horizontal safe area so they stay visible on phones. Vanishing point near 51% height, dashboard in bottom quarter, quiet sky in upper third.”

## Ливрея APXGP в предыдущей версии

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

# Mjölnir Lost

A Mario-style Viking platformer. Loki has stolen Thor's hammer, and you chase him through eleven Norse realms:
Midgard, Járnviðr (the Iron Wood), Jötunheim, Muspelheim, Svartalfheim, Ægir's Sea, Niflheim, Helheim, Vanaheim, Alfheim and Asgard, in the order of the story and roughly from easiest to hardest (each realm keeps its own layouts; a journey saved under the old order keeps its realm), with 3 stages each (1-1 to 11-3). Stages 1-2 of a
realm end at a rune gate; in stage 3 Thor almost grabs Mjölnir, but Loki snatches it and flees to the next realm. In
Asgard 11-3, Thor finally takes it back.

Stage 1 of every realm is hand-built (with the Völva's lessons) and continues into a generated stretch. Stages 2-3 are assembled by `genStage()` from
hand-made chunks drawn from a shuffled deck (stone columns, bridges, falling-board runs, stair pyramids, ambushes,
storms with foes caught in them, and each realm's own enemies) (gaps, plank pits, wolf packs, draugar, ravens, rune blocks, hills, spikes, sheep jumps, stairs and
lightning storms), seeded so they are the same every time and getting harder each stage. A realm map on the title
screen lets you replay any unlocked stage.

The art style is dark, misty chibi-anime: ink-outlined characters with big anime eyes, layered moonlit landscapes,
fog, glowing runes and fireflies. Loki follows the old myths rather than Marvel: a sly shapeshifter with wild black hair, ram horns, dark blue eyes, a royal-blue cloak over black leather and blue seiðr flame
(repainted from the green original with FLUX.2 edits, `assets/raw/loki_blue.png`, finished by `tools/loki_finish.py`). Thor wears dark
earthy colours: green mail, brown trousers and a burnt-orange cloak (`assets/raw/thor_earth.png`, `thorpose_earth.png`), with bright
green eyes from `tools/eye_colour.py`. The soundtrack is seven recorded tracks (made with the music AI Donna, originals in `assets/raw/music/`), cut into
seamless loops by `tools/build_music.py`: a menu theme (title screen: Google Lyria 3.5 via Pollinations, `assets/raw/music/menu_lyria.mp3`),
Asgard's own theme for all three stages (song B of the ElevenLabs Music v2.5 takes via Pollinations, `assets/raw/music/asgard_elevenlabs.mp3`),
a triumphant golden-halls theme for the hidden Valhalla diamond realm (ElevenLabs Music v2.5 via Pollinations, `assets/raw/music/valhalla_elevenlabs.mp3`),
an anthem for Midgard, adventure (Alfheim), Vanaheim's own playful theme, cold and death (Niflheim), fire and storm
(Muspelheim), and own themes for Jötunheim, Járnviðr, Helheim, Ægir's Sea and Svartalfheim (ElevenLabs Music v2.5 via
Pollinations, `assets/raw/music/<realm>_elevenlabs.mp3`): every realm has its own track at its own pitch. The hero theme
is kept for when the recorded tracks are missing; a fast track plays for the Rainbow Rush.
Lightning strikes on the beat: `tools/beat_grid.py` measures each loop's beat grid (`assets/sounds/music_beats.json`,
embedded as `MUSIC_BEAT`), and every storm volley lands on the next beat of the playing track (the warning is never
shorter than before, at most one beat longer). Without sound the storms keep their own timing.
Thor's goat chariot, drawn by Tanngrisnir and Tanngnjóstr (two chubby, fluffy white goats with pointed dark patches around their
angry red eyes and a different pair of horns each, a Z-Image Turbo painting cut by `tools/build_goatcart.py` from `assets/raw/goatcart.png`, with the team's faces, horns and
gallop and standing poses from Nano Banana 2 and FLUX.1 Kontext edits via Pollinations, `assets/raw/goatcart_team_*.png`), fetches him at the end of every
realm: it rumbles down out of the clouds, he hops in and the goats pull him off into the sky. It never appears inside a stage,
only after the third stage of a realm. Sleipnir now carries Odin: at the end of the hidden
Valhalla realm the Allfather swoops down on him (two painted riding frames, `assets/raw/odin_sleipnir.png`, FLUX.2 Flex via
Pollinations), hops out of the saddle and the feast begins.
Rows of coins that used to hover at Thor's head height are spread out when a level is built: some at running height, some high
up for a jump, some in an arc.
The animals have real voices, cut by `tools/cut_sfx.py` from field recordings on Wikimedia Commons (originals in `assets/raw/sfx/`):
a short, high lamb's bleat when Thor bounces on a sheep ("Sheep bleating", earthcalling, public domain, cut short and pitched up),
now and then a wolf howling far off in the woods when a wolf steps onto the screen (muffled and quiet) ("Wolf howls", U.S. Fish and Wildlife Service, public domain) and the raven's angry caw as it dives
(Yellowstone sound library, National Park Service, public domain). The eagle's screech before its swoop, the serpent's long hiss
when it appears and before it strikes, and the boar's heavy breathing before it charges are synthesized.
Without them the game falls back to its own music, epic quest music rendered once per realm into a seamless loop: a driving string ostinato,
war drums and toms, a heroic horn melody, choir and cymbals, with its own chord progression per realm.

Open `index.html` in any modern browser. It's one self-contained file with no build step and no assets. All art is
drawn on a canvas and all sound is synthesized with WebAudio. (The only external request is the Google Fonts
stylesheet, and the game falls back to system fonts without it.)

## Controls

| Action | Keyboard | Touch |
| --- | --- | --- |
| Run | ← → or A / D | ◀ ▶ |
| Jump (hold for higher) | Space, W or ↑ | JUMP |
| Sprint | Shift (or X) | – |
| Pause / sound | P / M | top-right buttons |

## What's in it

- **Lightning storms** are the main enemy. A glowing Thurisaz rune (ᚦ) appears on the ground about a second before a
  bolt hits that spot. Each storm follows its own pattern: sweeping left or right, bouncing back and forth, alternating
  checkerboards, random rain, or hunting your position. You have to move forward and back to slip through. Stone roofs
  shelter you, and lightning also knocks out wolves and scorches sheep.
- **Wolves** of Fenrir's blood patrol, and from the Iron Wood onward some of them pounce. Stomp them like goombas.
- **Draugar**, the undead Vikings of the barrows, need two stomps: one knocks the helmet off, the second sends them back to Hel.
- **Ravens** circle overhead, and their eye turns red just before they dive at you.
- **Ægir's Sea** is a water realm: at the start of each stage Thor jumps into a Viking longship and sails the whole
  stage through a storm. The boat jumps with him. Great waves roll in and must be jumped, narwhals leap out of the
  water (stomp them or stay clear), and lightning, ravens and floating rune blocks wait above the waves.
  Sea stacks, and icebergs as the longship nears Niflheim (`searock`, painted via Pollinations Nano Banana 2), stand in
  the way: the ship can't sail through them, not even in a rainbow rush, so they must be jumped (or landed on).
- **Svartalfheim**, the deep halls of the dwarves: plenty of dark elves, often in pairs, rush at you as soon as they see you, and Viking dwarves
  march along and hurl their axes in spinning arcs (walking empty-handed until they fetch another)
  (dodge, then stomp them), and stalactites tremble and fall when you walk below them, (a painted dripstone turning into amethyst, `assets/raw/stalactite_ext.jpg`) their crystal tips glowing as a
  warning.
- **Jötunheim**, the frost giant pass: the eagles of Hræsvelgr (the giant in eagle's shape) circle above, follow you, screech and swoop
  down in a long arc, or drop a stone when they are right above you; stomp them. Frost giants hurl ice boulders and cannot be beaten.
- **Járnviðr**: Fjalarr, the blood-red rooster of the Gallows Wood (Völuspá), perches on stumps and crows now and then
  (`assets/raw/fjalarr_0.png`/`_1.png`, cut with `tools/aligned_sprite.py`; crow generated with ElevenLabs sound effects via Pollinations,
  `assets/raw/sfx/rooster_crow_elevenlabs.mp3`). No draugar in Járnviðr, Jötunheim or Muspelheim; they first rise in Niflheim.
- **Muspelheim**: the sons of Muspell, fire giants of black basalt with lava in their cracks (`assets/raw/firegiant_*.png`,
  Nano Banana 2 restylings of the frost giant poses, built by `tools/build_giant.py firegiant`), stand their ground like the
  frost giants and hurl glowing lava boulders. Surtr with his flaming sword towers in the haze of all three backdrops
  (`assets/raw/bg_muspelheim*_surtr.png`).
- **Svartalfheim**: forge flies (a Z-Image Turbo painting via Hugging Face, `assets/raw/forgefly_0.png`, with a downstroke
  frame and a knocked-out pose on its back by Nano Banana 2, `forgefly_1.png`, `forgefly_2.png`) hover in the halls and buzz at
  Thor in a zigzag; stomp them.
- **Niflheim**, the world of mist and ice: snow and drifting banks of fog; the first backdrop is now ice and fog instead of lightning (`assets/raw/bg_niflheim_v1_mist.png`),
  the second shows the dragon Níðhöggr
  gnawing the root of Yggdrasil (FLUX.1 Kontext dev on Hugging Face, `assets/raw/bg_niflheim_nidhogg.png`), another the
  steaming spring Hvergelmir in its ice cave. The völva tells of both.
- **Helheim**: the wolves are hellhounds of Garmr, the blood-stained hound of Gnipahellir: lean, short-haired black hounds
  with natural drooping Doberman ears, two long straight horns, a long whip tail with an arrowhead tip, ember eyes, a bloody
  chest and a broken chain (an original design by Nano Banana 2 via Pollinations, `assets/raw/garm_design.png`, carried over
  to the run sheet `garm.png` and the crouch/pounce/knocked-out sheet `garm2.png`; `tools/split_poses.py` pulls the poses
  apart where their tails reach under a neighbour and clears the light gaps between their legs; the fangs are toned ivory).
- The bounce sheep are white in the bright realms and black sheep in the dark ones (Járnviðr, Muspelheim, Svartalfheim,
  Niflheim, Helheim).
- **Vanaheim**: the main enemies are Freyja's golden-bristled battle boars, Hildisvíni and its kin (redrawn by Nano Banana 2 via
  Pollinations from the fire boar's four poses: golden bristles, ivory tusks and a small golden war helmet with knotwork,
  `assets/raw/hildisvini.png`): they paw the ground and charge, but spit no fire.
- **Valhalla**: the falling boards are the golden shields of its roof (Grímnismál 9), drawn in code as round shields lying
  flat and seen slightly from above, with painted quarters and a golden boss (`shieldTile`).
- **Alfheim**, the shining forest of the light elves: light elf archers shoot arrows of light once their bow glows and block stomps with their sun shields unless both hands are on the bow. The dark stags of Yggdrasil crouch and leap at you in big arcs: run under them
  or stomp them.
- **Helheim**, the cold realm of the dead: misty barrows, the river Gjöll and Hel's hall Éljúðnir. Draugr rise in
  numbers, Garm's wolves hunt you and carrion eagles swoop out of the fog.
- **Vanaheim**, the golden hills of the Vanir, with standing stones, the great oak and turf-roofed longhouses. Freyja's cats
  sit there in threes (calico, ginger and tuxedo), a little smaller than the wolves, washing a paw or, leg in the air,
  their bottom; when Thor comes close they leap up in fright and hop wildly around their spot (never into a pit), and
  scratch if they hit you (lightning only startles them, it never kills a cat). They spit and yowl when startled and let out a sinking
  cry when knocked out: two recorded clips ("angry cat" by tanweraman and "angry cat meow" by cartoon_music,
  Pixabay), trimmed into `assets/sounds/` and embedded; each coat plays them at its own pitch. The synthesized
  `yowl()` is only the fallback; once he is past they trot back and groom again. A stomp knocks a cat out, spiral eyes and
  all, like any other foe. Each cat has its own painted sheet (`assets/raw/cat_<coat>_sheet.png`, repainted with FLUX.2 Klein on Cloudflare in the wolf sprites' style from the earlier `_v1` sheets), cut into poses along their outlines
  by `tools/cats_fix.py`.
- **Fire boars** hunt you through Muspelheim: they trot toward you, paw the ground and charge with a trail of flame,
  and between charges (or when you are out of reach above them) they snort fireballs at you. Jump over them or stomp
  them and their fire goes out.
- **Fire serpents** lie coiled on the path in Muspelheim. When you come close they hiss and rear back, then snap low
  along the ground: jump over the bite, or stomp them. The pits there are lava.
- **Sheep** are bouncy trampolines that reach high platforms.
- **Touch controls** are carved runestones (painted stone disc via Higgsfield, runes drawn in SVG): ᚲ and its mirror
  to run, ᛏ (Tiwaz, the arrow rune) to jump; the rune glows when pressed.
- **The Völva**, a bald seeress with a ram-horned staff, turns to Thor and gives hints along the way.
- **Valkyries** fly by when you raise a checkpoint banner, and one carries Thor back when he falls.
- **Treasure** comes three ways: wooden rune coins (worth 1), rarer gold coins (worth 10, also inside some rune crates),
  and secret gems (worth 50) hidden inside one or two plain-looking stone blocks per stage. Every 100 earns an extra life.
- **Hidden ale**: one wooden tankard of ale is hidden in every stage, inside a plain stone block or a rune crate. Thor
  drinks it and starts a 10-second **Rainbow Rush**: he glows in rainbow colours, runs much faster, its own euphoric music plays,
  and every wolf, raven or draugr he touches is knocked out. Lightning can't hurt him either, but pits still can.
- **Valhalla**, the bonus realm: finishing the quest a second time opens it (and adds it to the title menu). Thor already
  carries Mjölnir; there are no enemies and no coins, only gems and boards that fall the moment you land on them.
  It is one long, unbroken run of 92 falling boards (trickier toward the end: more single boards, steeper steps, wider gaps on the way down): no banners, no resting stones, no Valkyrie to carry you, and gems
  never add extra lives here. A fall sends Thor back to the start. The gems are spinning, brilliant-cut diamonds with
  light flares, rendered once as a turning 3D model (`gemSheet`). At the
  end Odin welcomes Thor, they raise their horns and drink, and the Einherjar's Feast trophy is yours.
- Falling into a pit during a Rainbow Rush ends it: the Valkyrie brings Thor back without the rainbow.
- **Floating planks** hold for a moment after Thor lands on them, then shake, fall, and grow back a few seconds later.
- **Rune blocks** (ᚠ) give coins or a horn of mead (+1 shield, or +1 life when all shields are full).
- **Lightning-banner checkpoints** (a black and orange banner that unrolls when you reach it and shows a jagged bolt of polished golden lightning, made by `tools/flag_bolt.py`), 3 shields of health per life, and 3 lives. The shields carry over to the next stage as they are; they fill up again only with a horn of mead, a new life, a game over or a new game. Your furthest stage is saved.
- **The stone altar** at the end of each realm carries the runes ᛋ ᛏ ᛞ (Sowilo, Tiwaz, Dagaz: sun, warrior, victory).
- **Save & back to menu** in the pause menu keeps the stage, the last checkpoint, score, treasure and lives;
  **Continue** on the title screen carries on from there. The journey is also saved at the start of every stage.
- **Speech bubbles** in cutscenes can be skipped with a tap, Space or Enter.
- **Sleipnir**: when a realm is done and Loki has fled, Odin's eight-legged horse gallops down from the sky and
  carries Thor off to the next realm.
- **Trophy Hall**: trophies are a reward for playing again. During the first journey nothing is counted and the hall
  is hidden. Taking Mjölnir back for the first time earns the first trophy, Worthy of Mjölnir, and opens the hall on the
  title screen. Each trophy has its own painted cup (FLUX.2 Klein on Cloudflare Workers AI, `tools/trophy_cups.py`,
  `tools/build_trophies.py`) themed to it, with its rune carved into the metal (grooves, shading and inlay, `tools/carve_trophy_runes.py`). Counting trophies (wolves, eagles, gems, sheep jumps, Allfather...) show a gold progress bar
  and "12 / 20" in the hall. There is one trophy for each of the 24 runes of the Elder Futhark, all named from the myths (Andvari's
  Hoard, Mímir's Eye, Baldr's Blessing, Gullinbursti's Fall, Rán's Net, Brísingamen, Einherjar's Feast and more), plus one cursed trophy, the Angel of
  Death, for losing 5 lives in a single stage, and the Allfather's trophy for earning all the others, the cursed one included. Locked trophies are greyed out but say how to earn them.

Myth pass 2 (details a Norse enthusiast would notice):
- The eagles of Hræsvelgr are Scandinavian white-tailed eagles (havørn) with buff-brown heads, not American bald eagles
  (`assets/raw/eagle_havorn.png`, heads toned by `tools/havorn_heads.py`).
- Odin wears a deep blue hood (Síðhöttr, "deep hood") instead of a winged helmet, standing (`assets/raw/odin_hood.png`) and riding;
  Sleipnir under him shows all eight legs (`assets/raw/odin_sleipnir_hood.png`, legs doubled by `tools/odinride_legs.py`).
- The axe dwarves wear Viking-age spangenhelms with nose guards, no horns (`assets/raw/axedwarf_spangen.png`, poses pulled
  apart with `tools/split_poses.py`).
- The fire serpents are hoodless Norse ormr with dragon-like heads instead of cobras (`assets/raw/snake_ormr.png`).
- Mjölnir has its famously short handle (the forge fly stung Brokkr's eyelid).
- Glass lanterns are now torches on posts (`assets/raw/props_torch.png`; `tools/torch_unwhite.py` un-mixes the flame from its white background; in the game the flame flickers, stretches and sways and throws sparks, `drawTorch`).
- Alfheim's halls are stave-church-style timber halls, Asgard's palace is a great Norse hall roofed with golden shields, and
  the stone tower by Ægir's sea is a beacon fire (`assets/raw/bg_*_norse.png`).
- Texts: the hidden drink is a horn of mead throughout; draugar go back into their barrows; the dwarf smiths are Brokkr and
  Eitri (often called Sindri), with Sindri's golden hall at Niðavellir; the rune line spells Ægir correctly.
- The level generator no longer slips stray wolves or ravens into realms that have none.

Polish pass:
- Thor and Loki: leftover pale specks along their outlines (Loki's black hair) are repainted from their neighbours
  (`tools/despeckle_edges.py thor thorpose loki`, and the same pass over every other character sprite).
- The black sheep is the same sheep with only its wool repainted black (`assets/raw/sheep_black.png`, `assets/sheep_black.webp`).
- The golden rune crate lost its cream halo (`tools/crate_halo.py`).
- The runes on the hammer altar are carved into the painted stone itself, centred on its panel, as lit V-grooves with worn gold leaf (`tools/carve_altar.py`, `assets/raw/altar_carved.png`).
- The Valkyrie has pale platinum-blonde hair (`assets/raw/valkyrie_platinum.png`); the light elves a golden-yellow blonde.
- Fjalarr is an enemy in Járnviðr: he struts, crows when he spots Thor, charges and leaps spurs first; stomp him
  (`assets/raw/fjalarr_enemy.png`, sprite 'rooster').
- Huginn and Muninn have golden eyes and a golden rune breastplate with a blue valknut, Odin's colours (`assets/raw/huginn.png`);
  the enemy ravens keep blue eyes that turn red when they dive.
- The goat chariot glides in at an even speed, brakes only at the end and takes off at once.
- Difficulty rises through the whole journey: the realms' tiers run Midgard 0 to Asgard 6 (Ægir's Sea had been left at
  6), and the generator's difficulty follows progress through all 33 stages, not just the stage number.
- Niflheim (Niflhel, abode of the dead) has draugar instead of wolves; Muspelheim no ravens.



## Points, lives and the online ranking

- Coins: wooden rune coins 1, gold coins 10, hidden gems 100; every 1000 coins earn an extra life (the völva says so in Midgard 1-1).
  Coins give no points; they are kept after a finished run (for a shop that comes later).
- Points for each foe beaten, by how hard it is and how late it appears (`KILL_PTS`): Fjalarr and forge flies 100, wolves,
  ravens and cats 200, serpents and white wolves 250, fire boars, eagles and dwarves 300, dark elves, hellhounds and
  Hildisvíni 350, narwhals, draugar and stags 400, light elves 500. The score sits next to a horned ram skull with crossed bones in the HUD.
- The horn of mead gives a shield, or 100 points when all three shields are whole. The hidden Bifröst ale is in a random
  block every journey, never beyond 80 % of a stage.
- Finishing the quest adds 100 points per shield and 1000 per life left. A game over costs all points but keeps every coin.
- Fame Hall (Salón de la fama), the online ranking in the main menu (Top 10 only): at the end of a game (game over, victory, Valhalla feast) the score is checked
  against the Top 10, arcade style. If it makes the board, a dialog asks for a name (any name up to 16 characters, no
  email) and then shows the board with the new entry; a lower score is not asked about at all. Anyone can open the board from the main menu. The game
  talks to a Cloudflare Worker (`ranking/worker.js`, URL in `RANKING` in `index.html`) backed by a D1 database
  (`ranking/schema.sql`). The worker serves the top 10 (`GET /scores`) and checks new entries (`POST /scores`): names of
  1-16 characters, whole scores up to 99,999,999, and one entry per sender every 20 seconds (senders are stored only as a
  salted hash of the IP address).
- On phones the game vibrates on hits, stomps, nearby lightning, gems, extra lives and the victory.

## Painted art

Some art is generated (Higgsfield GPT Image 2.5 and Google Gemini) and lives in `assets/` as WebP: the Thor, Loki, wolf, raven
and draugr sprite sheets, sheep, the Völva, Sleipnir, the mead horn, the Valkyrie, Mjölnir, the rune coin, the checkpoint banners (black and orange with a painted golden lightning bolt, `tools/flag_bolt.py`; the older red raven banner, its raven swapped for a bolt by `tools/raven_to_bolt.py`, stays as the fallback), real amethyst crystal spikes for Svartalfheim, glossy obsidian spikes with lava cracks for Muspelheim (`assets/raw/obsidianspike_ext.jpg`), glacier ice spikes for the frozen realms, ground props (runestones, mushrooms, lanterns, bones, ice crystals, ferns, boulders, snow mounds, frost grass), rune crates, stone blocks, stakes, ice spikes, golden spears, bridge planks, the rune gate, Asgard braziers, shield racks and golden shrubs, and painted backdrops for all six realms, the Muspelheim fire boar and fire serpent, the Svartalfheim dwarf, two Svartalfheim cave backdrops, three Alfheim backdrops (day, dusk, night), three Helheim backdrops, the Alfheim stag, three Vanaheim backdrops, the longship, narwhal, great wave and storm backdrop of Ægir's Sea, Odin for the Valhalla feast (standing with Gungnir, welcoming, raising his horn) and a midday and a night backdrop for Asgard. Thor also has painted poses for cutscenes (lifting Mjölnir, shaking his fist, being carried off by the Valkyrie). The untouched originals are in `assets/raw/`.
`tools/prepare_sprite.py` keys out a white background, splits the poses and builds the atlas. `tools/embed_assets.py` embeds them into `index.html` so the
game stays one file. Every character or realm without a painted image keeps its code-drawn version, so new images can be
added one at a time: drop the `.webp` (and sprite frames in `sprites.json`) into `assets/` and rerun the script.

## Language

The game starts in Spanish (Argentina, with *vos*); the main menu switches to English ("Idioma / Language"), and the
choice is remembered. All text is written in English in the code and goes through `tr()` when drawn: the `ES` table
holds the translations and `ES_RX` the ones with numbers or names in them.

## Download and install

`python3 mjolnir/tools/build_dist.py` builds `mjolnir/dist/` (not in git):

- `mjolnir-lost-web.zip`: unzip it into a folder on the homepage (for example `/mjolnir-lost/`) and link to that
  folder. Served over HTTPS it is an installable app (PWA): on Android/Chrome "Install app" or "Add to home screen", on
  iPhone Share → "Add to Home Screen", on a PC the install icon in the address bar (Chrome/Edge). After the first visit it
  works offline, with its own icon, full screen.
- Installed apps update themselves: online the game page is always loaded fresh (network first), offline the last
  saved copy starts.
- `mjolnir-lost.html`: the whole game in one file to download; open it by double-click in any browser, no internet needed.

The installable build shows "Install as an app" in the main menu: on Android and desktop Chrome/Edge it opens the
browser's install dialog, on iPhone it shows the three steps with the Share icon.

Both embed the fonts, so nothing is loaded from the internet. Progress and trophies are kept per browser.

Once a journey has begun, the title menu offers **Continue** (the saved journey, or the furthest stage reached) and
**New game**, which after a confirmation wipes everything as on the very first start: progress, the saved journey,
trophies, stats and victories (and with them Valhalla). Sound and language settings stay.

The valknut on the title screen and the panel corners is a gold emblem made by `tools/make_valknut.py` from a
black-on-white valknut drawn for the game (`assets/raw/valknut.png`), coloured in the game's polished gold.
On the title screen it sits inside a gold ring of the 24 runes of the elder futhark that turns slowly around it
(`assets/valknut_ring.webp`, the rune shapes from `tools/runes.json`, exported from the game's own RUNES table).

Jötunheim has its frost giants: one to three jötnar per stage stand their ground and hurl ice boulders at Thor in a
high arc. They cannot be beaten, only dodged (painted via Pollinations, FLUX.2 Flex and FLUX.1 Kontext; atlas by
`tools/build_giant.py`).

In the hidden Valhalla realm Odin's ravens Huginn and Muninn (the raven sprite with golden eyes, `tools/raven_gold.py`) wait
beside the völva, fly ahead over the next gems to show Thor the way and, when the Allfather rides in, settle at his
shoulders and turn to watch Thor.

Svartalfheim (Niðavellir): the völva tells of the dwarf brothers Brokkr and Sindri who forged Mjölnir here. Dark elves
(dökkálfar, seiðr fire in hand; painted via Pollinations, Nano Banana 2 and FLUX.1 Kontext, `assets/raw/darkelf.png`)
rush at Thor in place of the old gnomes, there are no draugar, and dwarven forge anvils (`assets/raw/anvil.png`) clang,
glow and then spray a fountain of sparks that hurts.

Alfheim: the völva names Freyr as lord of the light elves. Light elf archers (ljósálfar, female, Viking braids, blue eyes, a silver circlet, a white Norse apron dress with oval brooches, glass beads, tablet-woven knotwork trim in northern-lights colours, a fur cape and leg wraps, with a
sun shield on her back; painted via Pollinations Nano Banana 2, `assets/raw/lightelf.png`, built by `tools/build_lightelf.py`
which keys out the white gaps between her hair strands but keeps the whites of her eyes) stand their ground, turn to Thor, draw their bow while the arrow tip glows (0.7 s) and loose
a straight arrow of light at chest height: jump over it, then stomp the archer. They replace most of the stags; the eagles moved to Jötunheim.
When Thor drops on her while her hands are free she throws her sun shield up over her head (fifth pose): he bounces off
unhurt with a clang ("BLOCKED!"); she can only be stomped while drawing or just after loosing an arrow.

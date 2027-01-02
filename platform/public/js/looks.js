// Aussehen der Spieler-Pucks: Farbe, Augen-Stil und Hut/Frisur (bewusst ohne Mund und Nase)
export const COLORS = ["#ff69b4", "#9c4ee6", "#2882ff", "#e82c2c", "#ffb020", "#2ec46a", "#20c8d8", "#f0f0f0"];

// Augen: 0 klassisch, 1 Kulleraugen, 2 grimmig, 3 Sonnenbrille, 4 verschlafen, 5 froehlich ^^,
// 6 Zyklop, 7 Roboter-Visier, 8 Knopfaugen
export const EYES = 9;

// Huete und Frisuren als Pixelbilder. Buchstaben: K Umriss, C Spielerfarbe, L hell, D dunkel,
// G/g Gold, W weiss, P/p rosa, R rot, B schwarz, V/v lila, Y gelb.
// drop = so viele Zeilen ragt das Bild in den Puck hinein, dx = seitlicher Versatz.
// Der Block zwischen den Markierungen ist reines JSON: die Reels (Python) lesen ihn mit.
/* HATS-JSON */
export const HAT_LIST = [
  { "name": "NONE", "map": [] },
  { "name": "SPIKES", "drop": 3, "map": [
    ".K..K..K.",
    "KDK.KDK.KDK",
    "KDDKDDDKDDK",
    ".KDDDDDDDK." ] },
  { "name": "FRINGE", "drop": 4, "map": [
    "..KKKKKKK..",
    ".KDDDDDDDK.",
    "KDDDDDDDDDK",
    "KDDKDDKDDDK",
    "KDK.K.KDK.K" ] },
  { "name": "CAP", "drop": 2, "map": [
    "..KKKKK....",
    ".KLCCCCK...",
    "KCCCCCCCK..",
    "KDDDDDDDDDK",
    ".KKKKKKKKK." ] },
  { "name": "CROWN", "drop": 2, "map": [
    "K...K...K",
    "KGK.KGK.KGK",
    "KGGKGGGKGGK",
    "KGRGGWGGRGK",
    "KKKKKKKKKKK" ] },
  { "name": "BOW", "drop": 2, "dx": 4, "map": [
    "KK...KK",
    "KPK.KPK",
    "KPPKPPK",
    "KPKpKPK",
    "KK.K.KK" ] },
  { "name": "EARS", "drop": 2, "map": [
    "K.........K",
    "KK.......KK",
    "KpK.....KpK",
    "KpCK...KCpK",
    "KCCK...KCCK" ] },
  { "name": "HORNS", "drop": 2, "map": [
    "K.........K",
    "KRK.....KRK",
    "KRRK...KRRK",
    ".KRK...KRK." ] },
  { "name": "TOP HAT", "drop": 2, "map": [
    "..KKKKKKK..",
    "..KBBBBBK..",
    "..KBWBBBK..",
    "..KBBBBBK..",
    "..KRRRRRK..",
    "KKBBBBBBBKK",
    "KKKKKKKKKKK" ] },
  { "name": "WIZARD", "drop": 2, "map": [
    ".....KK....",
    "....KVVK...",
    "....KVVK...",
    "...KVYVK...",
    "...KVVVVK..",
    "..KVVVvVK..",
    "KKVVVVVVVKK",
    "KKKKKKKKKKK" ] },
  { "name": "HALO", "drop": -2, "map": [
    ".YYYYY.",
    "Y.....Y",
    ".YYYYY." ] },
  { "name": "BEANIE", "drop": 3, "map": [
    "....KK....",
    "...KWWK...",
    "..KKKKKK..",
    ".KCCLCCCK.",
    "KCCCCLCCCK",
    "KWWWWWWWWK",
    "KKKKKKKKKK" ] }
];
/* END-HATS-JSON */
export const HATS = HAT_LIST.length;

// Augen und Hut stecken zusammen in einer Zahl (alte Profile 0..3 = Augen ohne Hut)
export const FACES = EYES * HATS;
export const packLook = (eye, hat) => (hat % HATS) * EYES + (eye % EYES);
export const unpackLook = (face) => { const f = Math.max(0, face | 0) % FACES; return [f % EYES, Math.floor(f / EYES)]; };

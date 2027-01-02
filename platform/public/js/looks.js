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
  { "name": "SPIKES", "main": "D", "drop": 3, "map": [
    ".K..K..K.",
    "KDK.KDK.KDK",
    "KDDKDDDKDDK",
    ".KDDDDDDDK." ] },
  { "name": "FRINGE", "main": "D", "drop": 4, "map": [
    "..KKKKKKK..",
    ".KDDDDDDDK.",
    "KDDDDDDDDDK",
    "KDDKDDKDDDK",
    "KDK.K.KDK.K" ] },
  { "name": "CAP", "main": "C", "drop": 2, "map": [
    "..KKKKK....",
    ".KLCCCCK...",
    "KCCCCCCCK..",
    "KDDDDDDDDDK",
    ".KKKKKKKKK." ] },
  { "name": "CROWN", "main": "G", "drop": 2, "map": [
    "K...K...K",
    "KGK.KGK.KGK",
    "KGGKGGGKGGK",
    "KGRGGWGGRGK",
    "KKKKKKKKKKK" ] },
  { "name": "BOW", "main": "P", "drop": 2, "dx": 4, "map": [
    "KK...KK",
    "KPK.KPK",
    "KPPKPPK",
    "KPKpKPK",
    "KK.K.KK" ] },
  { "name": "EARS", "main": "C", "drop": 2, "map": [
    "K.........K",
    "KK.......KK",
    "KpK.....KpK",
    "KpCK...KCpK",
    "KCCK...KCCK" ] },
  { "name": "HORNS", "main": "R", "drop": 2, "map": [
    "K.........K",
    "KRK.....KRK",
    "KRRK...KRRK",
    ".KRK...KRK." ] },
  { "name": "TOP HAT", "main": "B", "drop": 2, "map": [
    "..KKKKKKK..",
    "..KBBBBBK..",
    "..KBWBBBK..",
    "..KBBBBBK..",
    "..KRRRRRK..",
    "KKBBBBBBBKK",
    "KKKKKKKKKKK" ] },
  { "name": "WIZARD", "main": "V", "drop": 2, "map": [
    ".....KK....",
    "....KVVK...",
    "....KVVK...",
    "...KVYVK...",
    "...KVVVVK..",
    "..KVVVvVK..",
    "KKVVVVVVVKK",
    "KKKKKKKKKKK" ] },
  { "name": "HALO", "main": "Y", "drop": -2, "map": [
    ".YYYYY.",
    "Y.....Y",
    ".YYYYY." ] },
  { "name": "BEANIE", "main": "C", "drop": 3, "map": [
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

// Hut-/Haarfarbe: 0 = Standard (Spielerfarbe bzw. Originalfarbe des Huts), danach feste Farben
export const HAT_COLORS = [null, "#2a2438", "#6b3e1e", "#c0803a", "#f0d070", "#f0f0f0", "#ff69b4", "#9c4ee6", "#2882ff",
  "#20c8d8", "#2ec46a", "#e82c2c", "#ffb020"];
export const TINTS = HAT_COLORS.length;

// Augen, Hut und Hutfarbe stecken zusammen in einer Zahl (alte Profile 0..3 = Augen ohne Hut)
export const FACES = EYES * HATS * TINTS;
export const packLook = (eye, hat, tint = 0) => ((tint % TINTS) * HATS + (hat % HATS)) * EYES + (eye % EYES);
export const unpackLook = (face) => {
  const f = Math.max(0, face | 0) % FACES;
  return [f % EYES, Math.floor(f / EYES) % HATS, Math.floor(f / (EYES * HATS))];
};

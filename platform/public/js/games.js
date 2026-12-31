// Welche Spiele es online gibt (Server und Browser teilen sich diese Liste)
export const GAMES = {
  sumoice: {
    title: "SUMO ICE", rule: "PUSH THEM INTO THE WATER", button: "DASH", skill: [0.35, 0.85],
    help: "Push the others into the water.<br>Drag to steer · <b>DASH</b> to ram · ⭐ makes you heavy.",
  },
  blockstack: {
    title: "BLOCK STACK", rule: "MOST LINES IN 2:00 WINS", button: "TURN", skill: [0.1, 0.55],
    help: "Your own board – most lines after 2:00 wins. Clear 2+ lines at once to send trash to your rivals. "
      + "Top out and you're out (your lines count).<br>"
      + "Pad ← → move (hold to slide) · ↓ faster · ↑ drop · <b>TURN</b> rotates<br><small>Keys: ← → ↓ · ↑ turn · space drop</small>",
  },
  snakes: {
    title: "LIGHT SNAKES", rule: "LAST SNAKE MOVING WINS", button: "BOOST", skill: [0, 0.4],
    help: "Your snake leaves a wall of light. Don't crash into any wall – last one moving wins.<br>"
      + "Tap the arrows to turn – slide your thumb for quick zigzags · <b>BOOST</b> for a short burst · ◆ = free boost",
  },
  coinmaze: {
    title: "COIN MAZE", rule: "MOST COINS IN 1:00 WINS", button: "SPRINT", skill: [0.1, 0.5],
    help: "Grab the most coins in 1:00. Slimes cost you a quarter of your coins – ◆ crystals let you catch them (+5).<br>"
      + "Tap an arrow to choose your next turn · <b>SPRINT</b> for a short burst",
  },
  quadpong: {
    title: "QUAD PONG", rule: "3 MISSES AND YOU'RE OUT", button: "SMASH", skill: [0.25, 0.75],
    help: "Defend your wall – you're always at the bottom. 3 misses and you're out, last one standing wins.<br>"
      + "Slide your thumb ← → and the paddle follows it like a slider · <b>SMASH</b> makes your next hit extra fast",
  },
  bombgrid: {
    title: "BOMB GRID", rule: "LAST ONE STANDING WINS", button: "BOMB", skill: [0.2, 0.7],
    help: "Drop bombs, blast crates, grab power-ups – last one standing wins. From 0:45 the arena closes in.<br>"
      + "Hold an arrow to walk · <b>BOMB</b> drops a bomb · don't stand in the blast!",
  },
  lavaclimb: {
    title: "LAVA CLIMB", rule: "CLIMB FAST - THE LAVA RISES", button: "JUMP", skill: [0.1, 0.55],
    help: "Jump from ledge to ledge – the lava keeps rising. Cracked ledges break, springs launch you up.<br>"
      + "Slide your thumb ← → and your climber runs along (also in the air) · <b>JUMP</b> to jump",
  },
};
// Spiel des Tages (deutsche Zeit), Index = Wochentag (0 = Sonntag) – wie der Reel-Wochenplan
export const DAILY_PLAN = ["lavaclimb", "blockstack", "snakes", "coinmaze", "quadpong", "bombgrid", "sumoice"];
export const WEEKDAYS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
export function berlinWeekday(ms = Date.now()) {
  const wd = new Intl.DateTimeFormat("en-US", { timeZone: "Europe/Berlin", weekday: "short" }).format(new Date(ms));
  return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(wd);
}
export const dailyGame = (ms = Date.now()) => DAILY_PLAN[berlinWeekday(ms)];

export function botSkill(game, rand = Math.random) {
  const [lo, hi] = (GAMES[game] || GAMES.sumoice).skill;
  return lo + rand() * (hi - lo);
}

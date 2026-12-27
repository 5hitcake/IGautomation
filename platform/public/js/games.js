// Welche Spiele es online gibt (Server und Browser teilen sich diese Liste)
export const GAMES = {
  sumoice: {
    title: "SUMO ICE", rule: "PUSH THEM INTO THE WATER", button: "DASH", skill: [0.35, 0.85],
    help: "Push the others into the water.<br>Drag to steer · <b>DASH</b> to ram · ⭐ makes you heavy.",
  },
  blockstack: {
    title: "BLOCK STACK", rule: "MOST POINTS IN 2:00 WINS", button: "TURN", skill: [0.15, 0.6],
    help: "Your own board – clear lines for points (more at once = more). 2+ lines send trash to your rivals. "
      + "Top out and you're out. Most points after 2:00 wins.<br>"
      + "Stick ← → move · ↓ faster · flick ↑ drop · <b>TURN</b> rotates<br><small>Keys: ← → ↓ · ↑ turn · space drop</small>",
  },
};
export function botSkill(game, rand = Math.random) {
  const [lo, hi] = (GAMES[game] || GAMES.sumoice).skill;
  return lo + rand() * (hi - lo);
}

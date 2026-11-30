# Instagram-Profil für die Fadenbild-Seite (englischsprachig)

Profilbild, Name und Bio lassen sich nicht per API ändern – einmalig in der Instagram-App unter
**Profil → Profil bearbeiten** eintragen.

## Profilbild

Drei Vorschläge in `assets/string_art/profile/` (1080 × 1080, Instagram schneidet rund zu):

| Datei | Wirkung |
|---|---|
| `profilbild_c_portraet.jpg` | Fadenporträt – zeigt sofort, worum es geht (Empfehlung) |
| `profilbild_a_wurmloch.jpg` | farbige 3D-Illusion, fällt im Feed auf |
| `profilbild_b_kugel.jpg` | rote 3D-Kugel, sehr markant auch ganz klein |

## Name (fett, durchsuchbar)

`String Art | Nails & Thread`

## Benutzername (Vorschläge, Verfügbarkeit in der App prüfen)

**`@stringart.daily`** (festgelegt – in der App umbenennen; im Repo bereits eingetragen)

**Wichtig:** Wenn sich der Benutzername ändert, muss er auch in
`content/string_art/motifs.json` → `account.instagram_username` angepasst werden. Das Posting
prüft vor jedem Upload, dass der Zugang wirklich zu diesem Account gehört, und bricht sonst ab.

## Bio (max. 150 Zeichen)

```
🧵 Portraits made from nails & a single thread
🎁 Get YOUR portrait as a reel – only €5
📸 Upload a selfie, free preview 👇
```

Link-Feld: `https://5hitcake.github.io/IGautomation/studio/` (Titel: „🎁 Your portrait in thread“)

Der Link führt bewusst auf die Studio-Seite und nicht direkt zu Ko-fi: Dort gibt es die kostenlose
Vorschau und die Bestellnummer, die der Kunde danach beim Bezahlen auf Ko-fi angibt.
Unter jedem Reel steht passend dazu der Hinweis aus `content/support.json` → `string_art`.

## Kategorie

Profil bearbeiten → Kategorie: **Artist** (oder „Digital Creator“).

## Alte Jota-Labs-Beiträge

Vorhandene Posts passen nicht mehr zum Thema – archivieren statt löschen (Beitrag → ⋯ → Archivieren),
dann bleiben Likes/Kommentare erhalten und man kann sie später wiederherstellen.
Der tägliche Jota-Labs-Story-Workflow (`jotalabs_story.yml`) ist auf dem Branch bereits ohne Zeitplan.

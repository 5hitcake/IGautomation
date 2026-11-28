/* Effekte der Studio-Seite: 3D-Fadenskulptur im Hintergrund, Einblenden + 3D-Kippen der Platten,
   aufklappbare Schritte und weiches Scrollen (Lenis). Bei "Bewegung reduzieren" nur das Noetigste. */
(() => {
  "use strict";
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const finePointer = matchMedia("(hover: hover) and (pointer: fine)").matches;

  // ---------------------------------------------------------------- Aufklappbare Schritte
  const steps = [...document.querySelectorAll(".step")];
  const setOpen = (step, open) => step.querySelector(".toggle").setAttribute("aria-expanded", String(open));
  steps.forEach((step) => {
    setOpen(step, !step.classList.contains("locked"));
    step.querySelector(".toggle").addEventListener("click", (e) => {
      const btn = e.currentTarget;
      btn.setAttribute("aria-expanded", String(btn.getAttribute("aria-expanded") !== "true"));
    });
    // freigeschaltet -> aufklappen, gesperrt -> zuklappen
    new MutationObserver(() => setOpen(step, !step.classList.contains("locked")))
      .observe(step, { attributes: true, attributeFilter: ["class"] });
  });

  if (calm) return;

  // ---------------------------------------------------------------- Einblenden beim Scrollen
  const boards = [...document.querySelectorAll(".board")];
  boards.forEach((b) => b.classList.add("reveal"));
  const io = new IntersectionObserver((entries) => {
    entries.forEach((en) => { if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); } });
  }, { threshold: 0.12 });
  boards.forEach((b) => io.observe(b));

  // ---------------------------------------------------------------- 3D-Kippen zur Maus
  if (finePointer) {
    boards.forEach((b) => {
      b.addEventListener("pointermove", (e) => {
        if (b.classList.contains("locked")) return;
        const r = b.getBoundingClientRect();
        const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
        b.style.transform = `perspective(1100px) rotateX(${(-y * 3).toFixed(2)}deg) rotateY(${(x * 4).toFixed(2)}deg) translateZ(4px)`;
        b.style.setProperty("--sx", (8 - x * 14).toFixed(1));
        b.style.setProperty("--sy", (14 - y * 10).toFixed(1));
        b.classList.add("tilt");
      });
      b.addEventListener("pointerleave", () => { b.style.transform = ""; b.classList.remove("tilt"); });
    });
  }

  // ---------------------------------------------------------------- Weiches Scrollen
  window.addEventListener("load", () => {
    if (!window.Lenis) return;
    const lenis = new window.Lenis({ lerp: 0.09, wheelMultiplier: 0.9 });
    const raf = (t) => { lenis.raf(t); requestAnimationFrame(raf); };
    requestAnimationFrame(raf);
    window.studioLenis = lenis;
  });

  // ---------------------------------------------------------------- 3D-Fadenskulptur (Hyperboloid)
  const c = document.getElementById("bg");
  const g = c.getContext("2d");
  let W = 0, H = 0, dpr = 1;
  const resize = () => {
    dpr = Math.min(2, devicePixelRatio || 1);
    W = c.width = Math.round(innerWidth * dpr);
    H = c.height = Math.round(innerHeight * dpr);
  };
  resize();
  addEventListener("resize", resize);

  const N = 84;                      // Naegel pro Ring
  const twist = Math.round(N * 0.38); // Verdrehung -> Taille des Hyperboloids
  const dust = Array.from({ length: 46 }, () => ({
    x: Math.random(), y: Math.random(), z: Math.random(), s: 0.3 + Math.random() * 0.7,
  }));
  let mx = 0, my = 0, tmx = 0, tmy = 0, lastScroll = scrollY, spin = 0, spinBoost = 0;
  addEventListener("pointermove", (e) => { tmx = e.clientX / innerWidth - 0.5; tmy = e.clientY / innerHeight - 0.5; });
  addEventListener("scroll", () => { spinBoost += Math.min(0.08, Math.abs(scrollY - lastScroll) * 0.0004); lastScroll = scrollY; }, { passive: true });

  function project(x, y, z, cx, cy, f) {
    const s = f / (f + z);
    return [cx + x * s, cy + y * s, s];
  }

  function frame(t) {
    if (document.hidden) { requestAnimationFrame(frame); return; }
    mx += (tmx - mx) * 0.04; my += (tmy - my) * 0.04;
    spin += 0.0022 + spinBoost; spinBoost *= 0.92;
    g.clearRect(0, 0, W, H);

    const wide = W > H * 1.1;
    const R = wide ? Math.min(W * 0.42, H * 0.66) : W * 0.5;  // breiter als der Inhalt: ragt seitlich hervor
    const cx = W * 0.5;
    const cy = H * 0.5 - (scrollY * dpr * 0.08) % (H * 0.15);
    const hgt = R * 1.25, f = R * 3.2;
    const tiltX = 0.35 + my * 0.5, tiltY = mx * 0.8;
    const cosX = Math.cos(tiltX), sinX = Math.sin(tiltX);

    const ring = (yy, offset) => {
      const pts = [];
      for (let i = 0; i < N; i++) {
        const a = spin + tiltY + ((i + offset) / N) * Math.PI * 2;
        let x = Math.cos(a) * R, z = Math.sin(a) * R, y = yy;
        const y2 = y * cosX - z * sinX, z2 = y * sinX + z * cosX;   // Neigung um die X-Achse
        pts.push(project(x, y2, z2, cx, cy, f));
      }
      return pts;
    };
    const top = ring(-hgt / 2, 0), bot = ring(hgt / 2, 0);

    g.lineWidth = Math.max(1, dpr * 0.8);
    for (let i = 0; i < N; i++) {
      const a = top[i], b = bot[(i + twist) % N], b2 = bot[(i - twist + N) % N];
      const depth = (a[2] + b[2]) / 2;           // vorne heller, hinten blasser
      const alpha = Math.max(0.05, Math.min(0.42, (depth - 0.72) * 1.4));
      g.strokeStyle = i % 7 === 0 ? `rgba(214,92,80,${alpha})` : `rgba(246,236,220,${alpha})`;
      g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke();
      g.strokeStyle = `rgba(246,236,220,${alpha * 0.55})`;
      g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b2[0], b2[1]); g.stroke();
    }
    for (const p of top.concat(bot)) {
      g.fillStyle = `rgba(230,224,214,${Math.min(0.9, (p[2] - 0.7) * 2.2)})`;
      g.beginPath(); g.arc(p[0], p[1], 1.8 * dpr * p[2], 0, Math.PI * 2); g.fill();
    }

    // schwebende Lichtpartikel (Tiefe = Parallaxe)
    for (const d of dust) {
      d.y -= 0.00025 * d.s; if (d.y < -0.05) { d.y = 1.05; d.x = Math.random(); }
      const px = (d.x + mx * 0.04 * d.z) * W, py = (d.y + my * 0.03 * d.z) * H;
      const r = (0.8 + d.z * 1.8) * dpr;
      const glow = g.createRadialGradient(px, py, 0, px, py, r * 4);
      glow.addColorStop(0, `rgba(255,230,190,${0.35 * d.s})`);
      glow.addColorStop(1, "rgba(255,230,190,0)");
      g.fillStyle = glow; g.beginPath(); g.arc(px, py, r * 4, 0, Math.PI * 2); g.fill();
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();

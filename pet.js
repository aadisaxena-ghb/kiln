/* Kiln 3D Origami Fox Cursor Pet & Pet Settings */
(() => {
  'use strict';

  const STORE_KEY = 'kiln_pet_v1';
  const DEFAULTS = { activePet: 'origami-fox', enabled: true, size: 48, stopDist: 52, pdfReactions: true };
  let prefs = { ...DEFAULTS };
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (raw) prefs = { ...DEFAULTS, ...JSON.parse(raw) };
  } catch {}
  const savePrefs = () => {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(prefs)); } catch {}
  };

  /* ---- 3D Vector Math & Low-Poly Origami Fox Mesh ---- */
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const lerpPt = (p, q, t) => [lerp(p[0], q[0], t), lerp(p[1], q[1], t), lerp(p[2], q[2], t)];
  const vSub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const vAdd = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const vCross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const vDot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const vNorm = a => {
    const l = Math.hypot(a[0], a[1], a[2]) || 1;
    return [a[0] / l, a[1] / l, a[2] / l];
  };
  const rotX = (p, a) => { const c = Math.cos(a), s = Math.sin(a); return [p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c]; };
  const rotY = (p, a) => { const c = Math.cos(a), s = Math.sin(a); return [p[0] * c + p[2] * s, p[1], -p[0] * s + p[2] * c]; };
  const rotZ = (p, a) => { const c = Math.cos(a), s = Math.sin(a); return [p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2]]; };

  const MATS = {
    orange: [[226, 114, 48], [158, 68, 22], [250, 162, 92]],
    cream:  [[242, 232, 218], [192, 180, 166], [254, 250, 244]],
    dark:   [[54, 46, 44], [28, 23, 22], [88, 76, 72]],
    eye:    [[26, 22, 22], [16, 13, 13], [50, 44, 44]],
  };
  const LIGHT = vNorm([-0.36, 0.72, 0.58]);

  function buildFoxTris(runBlend, legPhase, armReach, headYaw, headPitch, headRoll, tailWag, thinkAmt, doubtAmt, tuckAmt) {
    const tris = [];
    const addTriOut = (a, b, c, mat, center) => {
      const n = vCross(vSub(b, a), vSub(c, a));
      const mid = [(a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3, (a[2] + b[2] + c[2]) / 3];
      tris.push(vDot(n, vSub(mid, center)) < 0 ? [a, c, b, mat] : [a, b, c, mat]);
    };
    const addQuadOut = (a, b, c, d, mat, center) => { addTriOut(a, b, c, mat, center); addTriOut(a, c, d, mat, center); };
    const addTriDir = (a, b, c, mat, dir) => {
      const n = vCross(vSub(b, a), vSub(c, a));
      tris.push(vDot(n, dir) < 0 ? [a, c, b, mat] : [a, b, c, mat]);
    };

    const pitch = lerp(0.0, 0.65, runBlend) - 0.12 * doubtAmt;
    const bodyLift = lerp(0.0, 0.14, runBlend);
    const bodyXf = p => { const r = rotX(p, pitch); return [r[0], r[1] + bodyLift, r[2]]; };

    const bCenter = bodyXf([0, -0.14, 0]);
    const bm = {};
    const rawBm = {
      neck_c: [0, 0.20, 0.14], neck_b: [0, 0.22, -0.14], neck_l: [-0.20, 0.18, 0.02], neck_r: [0.20, 0.18, 0.02],
      chest_top: [0, 0.15, 0.25], chest_mid: [0, -0.08, 0.29], chest_bot: [0, -0.42, 0.20],
      sh_l: [-0.24, 0.04, 0.14], sh_r: [0.24, 0.04, 0.14], hip_l: [-0.28, -0.36, -0.04], hip_r: [0.28, -0.36, -0.04],
      back_mid: [0, 0, -0.25], rump: [0, -0.38, -0.26], bot_c: [0, -0.46, 0],
    };
    for (const k in rawBm) bm[k] = bodyXf(rawBm[k]);
    [
      ['neck_c', 'chest_top', 'sh_l', 'cream'], ['neck_c', 'sh_r', 'chest_top', 'cream'],
      ['chest_top', 'chest_mid', 'sh_l', 'cream'], ['chest_top', 'sh_r', 'chest_mid', 'cream'],
      ['chest_mid', 'chest_bot', 'sh_l', 'cream'], ['chest_mid', 'sh_r', 'chest_bot', 'cream'],
      ['sh_l', 'chest_bot', 'hip_l', 'orange'], ['sh_r', 'hip_r', 'chest_bot', 'orange'],
      ['neck_c', 'sh_l', 'neck_l', 'orange'], ['neck_c', 'neck_r', 'sh_r', 'orange'],
      ['neck_l', 'sh_l', 'hip_l', 'orange'], ['neck_r', 'hip_r', 'sh_r', 'orange'],
      ['neck_l', 'hip_l', 'back_mid', 'orange'], ['neck_r', 'back_mid', 'hip_r', 'orange'],
      ['neck_l', 'back_mid', 'neck_b', 'orange'], ['neck_r', 'neck_b', 'back_mid', 'orange'],
      ['neck_l', 'neck_b', 'neck_c', 'orange'], ['neck_r', 'neck_c', 'neck_b', 'orange'],
      ['back_mid', 'hip_l', 'rump', 'orange'], ['back_mid', 'rump', 'hip_r', 'orange'],
      ['hip_l', 'chest_bot', 'bot_c', 'orange'], ['hip_r', 'bot_c', 'chest_bot', 'orange'],
      ['hip_l', 'bot_c', 'rump', 'orange'], ['hip_r', 'rump', 'bot_c', 'orange'],
    ].forEach(([a, b, c, m]) => addTriOut(bm[a], bm[b], bm[c], m, bCenter));

    const segPrism = (p0, p1, r0, r1, mat) => {
      const ax0 = vSub(p1, p0), al = Math.hypot(ax0[0], ax0[1], ax0[2]) || 1;
      const ax = [ax0[0] / al, ax0[1] / al, ax0[2] / al];
      const up = Math.abs(ax[2]) < 0.85 ? [0, 0, 1] : [1, 0, 0];
      const side = vNorm(vCross(up, ax)), fwd = vNorm(vCross(ax, side));
      const ring = (pt, r) => [
        vAdd(pt, [side[0] * r, side[1] * r, side[2] * r]),
        vAdd(pt, [fwd[0] * r, fwd[1] * r, fwd[2] * r]),
        vAdd(pt, [-side[0] * r, -side[1] * r, -side[2] * r]),
        vAdd(pt, [-fwd[0] * r, -fwd[1] * r, -fwd[2] * r]),
      ];
      const ra = ring(p0, r0), rb = ring(p1, r1);
      const midC = [(p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, (p0[2] + p1[2]) * 0.5];
      for (let k = 0; k < 4; k++) { const kn = (k + 1) % 4; addQuadOut(ra[k], ra[kn], rb[kn], rb[k], mat, midC); }
      addQuadOut(rb[0], rb[1], rb[2], rb[3], mat, midC);
    };

    const addLeg = (sx, sy, sz, ang, reachExt, isFront, isRight) => {
      if (isFront && isRight && thinkAmt > 0.01) {
        const hPt = bodyXf([sx, sy, sz]);
        const kPt = lerpPt([hPt[0], hPt[1] - 0.21, hPt[2] + 0.02], [hPt[0] + 0.02, hPt[1] + 0.08, hPt[2] + 0.24], thinkAmt);
        const pPt = lerpPt([kPt[0], kPt[1] - 0.23, kPt[2] + 0.03], [0.06, hPt[1] + 0.24, hPt[2] + 0.19], thinkAmt);
        segPrism(hPt, kPt, 0.082, 0.066, 'orange');
        segPrism(kPt, pPt, 0.064, 0.055, 'dark');
        segPrism(pPt, [pPt[0] - 0.02, pPt[1] + 0.04, pPt[2] + 0.04], 0.052, 0.034, 'dark');
        return;
      }
      let a, kb, l1, l2;
      if (isFront) {
        a = lerp(0.05, 0.18, runBlend) + ang * (1 - reachExt * 0.25) + reachExt * 0.82 + tuckAmt * 0.95;
        kb = lerp(0.02, 0.28, reachExt) + tuckAmt * 0.55;
        l1 = 0.21; l2 = 0.23;
      } else {
        a = lerp(-0.62, -0.14, runBlend) + ang + tuckAmt * 0.85;
        kb = lerp(0.82, 0.24, runBlend) + tuckAmt * 0.5;
        l1 = lerp(0.14, 0.18, runBlend); l2 = lerp(0.15, 0.19, runBlend);
      }
      const hPt = bodyXf([sx, sy, sz]);
      const kPt = [hPt[0], hPt[1] - Math.cos(a) * l1, hPt[2] + Math.sin(a) * l1];
      const pa = a + kb;
      const pPt = [kPt[0], kPt[1] - Math.cos(pa) * l2, kPt[2] + Math.sin(pa) * l2];
      segPrism(hPt, kPt, 0.082, 0.066, 'orange');
      segPrism(kPt, pPt, 0.064, 0.055, 'dark');
      segPrism(pPt, [pPt[0], pPt[1] - 0.01, pPt[2] + 0.085], 0.055, 0.036, 'dark');
    };

    const stride = 0.78 * runBlend;
    addLeg(-0.135, -0.02, 0.17, Math.sin(legPhase) * stride, armReach, true, false);
    addLeg(0.135, -0.02, 0.17, Math.sin(legPhase + Math.PI) * stride, armReach * 0.92, true, true);
    addLeg(-0.235, -0.22, -0.04, Math.sin(legPhase + Math.PI * 0.85) * stride, 0, false, false);
    addLeg(0.235, -0.22, -0.04, Math.sin(legPhase - Math.PI * 0.15) * stride, 0, false, true);

    const tRoot = bodyXf([0, -0.35, -0.18]);
    const idleCurveX = lerp(0.42, 0.0, runBlend);
    const tailPt = s => [
      tRoot[0] + Math.sin(tailWag * (0.4 + 0.6 * s)) * 0.18 * s + idleCurveX * Math.pow(s, 1.15),
      tRoot[1] + Math.pow(s, 1.25) * lerp(0.56, 0.24, runBlend),
      tRoot[2] - lerp(0.32, 0.62, runBlend) * s,
    ];
    const tRing = (s, r) => {
      const c = tailPt(s);
      return [[c[0], c[1] + r, c[2] + r * 0.25], [c[0] + r, c[1], c[2]], [c[0], c[1] - r, c[2] - r * 0.25], [c[0] - r, c[1], c[2]]];
    };
    const tc1 = tailPt(0.44), tc2 = tailPt(0.74), tip = tailPt(1.06);
    const r0 = tRing(0.05, 0.085), r1 = tRing(0.44, 0.16), r2 = tRing(0.74, 0.175);
    for (let k = 0; k < 4; k++) {
      const kn = (k + 1) % 4;
      addQuadOut(r0[k], r0[kn], r1[kn], r1[k], 'orange', tc1);
      addQuadOut(r1[k], r1[kn], r2[kn], r2[k], 'orange', tc2);
      addTriOut(r2[k], r2[kn], tip, 'cream', tc2);
    }

    const hPivot = bodyXf([0, 0.24, 0.08]);
    const hxf = p => vAdd(hPivot, rotY(rotX(rotZ(p, headRoll), headPitch), headYaw));
    const hCenter = hxf([0, 0.18, 0.04]);
    const topF = hxf([0, 0.46, 0.14]), topB = hxf([0, 0.44, -0.14]), browC = hxf([0, 0.26, 0.34]);
    const noseB = hxf([0, 0.14, 0.40]), noseT = hxf([0, 0.07, 0.44]), chin = hxf([0, -0.02, 0.34]);
    const jawB = hxf([0, -0.05, 0.02]), backC = hxf([0, 0.18, -0.32]);
    const fwdDir = vSub(hxf([0, 0, 1]), hxf([0, 0, 0]));

    [-1, 1].forEach(sgn => {
      const crS = hxf([sgn * 0.25, 0.41, 0.02]), crSb = hxf([sgn * 0.25, 0.35, -0.22]), temple = hxf([sgn * 0.38, 0.25, 0.14]);
      const cheekW = hxf([sgn * 0.50, 0.08, 0.12]), cheekF = hxf([sgn * 0.28, 0.06, 0.32]), cheekB = hxf([sgn * 0.30, 0.04, -0.16]);
      const eyeIn = hxf([sgn * 0.10, 0.18, 0.36]), eyeOut = hxf([sgn * 0.27, 0.20, 0.28]);
      [
        [topF, browC, crS], [browC, temple, crS], [browC, eyeOut, temple], [browC, noseB, eyeIn],
        [browC, eyeIn, eyeOut], [temple, eyeOut, cheekW], [eyeOut, cheekF, cheekW], [eyeOut, noseB, cheekF],
        [topF, crS, topB], [crS, crSb, topB], [crS, temple, crSb], [temple, cheekB, crSb], [temple, cheekW, cheekB],
        [topB, crSb, backC], [crSb, cheekB, backC],
      ].forEach(([a, b, c]) => addTriOut(a, b, c, 'orange', hCenter));
      [
        [cheekW, cheekF, chin], [cheekF, noseB, noseT], [cheekF, noseT, chin],
        [cheekW, chin, jawB], [cheekW, jawB, cheekB], [cheekB, jawB, backC],
      ].forEach(([a, b, c]) => addTriOut(a, b, c, 'cream', hCenter));

      const squint = (doubtAmt > 0.2 && sgn > 0) ? 0.55 : 1.0;
      const eyeTop = lerp(0.17, 0.205, squint);
      addQuadOut(hxf([sgn * 0.115, 0.17, 0.382]), hxf([sgn * 0.195, eyeTop, 0.352]), hxf([sgn * 0.25, 0.172, 0.320]), hxf([sgn * 0.17, 0.142, 0.362]), 'eye', hCenter);

      const earDroop = sgn < 0 ? -0.07 * doubtAmt : 0.0;
      const ebIn = hxf([sgn * 0.13, 0.39, 0.04]), ebOut = hxf([sgn * 0.37, 0.26, 0.00]), ebBk = hxf([sgn * 0.26, 0.34, -0.14]);
      const emIn = hxf([sgn * 0.25, 0.62 + earDroop, 0.00]), emOut = hxf([sgn * 0.40, 0.56 + earDroop, -0.02]), emBk = hxf([sgn * 0.33, 0.59 + earDroop, -0.10]);
      const etip = hxf([sgn * 0.37, 0.74 + earDroop * 1.3, -0.04]), ecMid = hxf([sgn * 0.28, 0.44, 0.03]), earC = hxf([sgn * 0.28, 0.48, -0.04]);
      addTriDir(ebIn, ecMid, emIn, 'orange', fwdDir); addTriDir(ebIn, ebOut, ecMid, 'cream', fwdDir);
      addTriDir(ecMid, emOut, emIn, 'cream', fwdDir); addTriDir(ebOut, emOut, ecMid, 'orange', fwdDir);
      addTriOut(ebIn, emIn, ebBk, 'orange', earC); addTriOut(ebBk, emIn, emBk, 'orange', earC);
      addTriOut(ebOut, ebBk, emOut, 'orange', earC); addTriOut(ebBk, emBk, emOut, 'orange', earC);
      addTriDir(emIn, emOut, etip, 'dark', fwdDir);
      addTriOut(emOut, emBk, etip, 'dark', earC); addTriOut(emBk, emIn, etip, 'dark', earC);
    });

    const nC = hxf([0, 0.09, 0.41]);
    [
      [hxf([-0.048, 0.09, 0.436]), hxf([0, 0.112, 0.436]), hxf([0, 0.055, 0.450])],
      [hxf([0, 0.112, 0.436]), hxf([0.048, 0.09, 0.436]), hxf([0, 0.055, 0.450])],
      [hxf([-0.048, 0.09, 0.436]), hxf([0.048, 0.09, 0.436]), hxf([0, 0.112, 0.436])],
    ].forEach(([a, b, c]) => addTriOut(a, b, c, 'eye', nC));

    return tris;
  }

  function drawOrigamiFox(targetCtx, fx, fy, size, yaw, bob, lean, legPhase, runBlend, armReach, tailWag, headYaw, headPitch, headRoll, flipPitch, thinkAmt, doubtAmt, tuckAmt) {
    const tris = buildFoxTris(runBlend, legPhase, armReach, headYaw, headPitch, headRoll, tailWag, thinkAmt, doubtAmt, tuckAmt);
    const scale = size * 0.72, cy = fy + size * 0.08;
    const proj = [];
    for (const [a, b, c, mat] of tris) {
      const pa = rotZ(rotY(rotX(a, flipPitch), yaw), lean);
      const pb = rotZ(rotY(rotX(b, flipPitch), yaw), lean);
      const pc = rotZ(rotY(rotX(c, flipPitch), yaw), lean);
      const n = vCross(vSub(pb, pa), vSub(pc, pa));
      if (n[2] <= 0) continue;
      const nn = vNorm(n), ndotl = clamp(vDot(nn, LIGHT), -1, 1);
      const [base, sh, hi] = MATS[mat];
      const col = ndotl >= 0
        ? base.map((v, i) => Math.round(lerp(v, hi[i], Math.pow(ndotl, 0.85) * 0.75)))
        : base.map((v, i) => Math.round(lerp(v, sh[i], Math.pow(-ndotl, 0.85) * 0.82)));
      proj.push({
        z: (pa[2] + pb[2] + pc[2]) / 3,
        col: `rgb(${col[0]},${col[1]},${col[2]})`,
        pts: [
          [fx + pa[0] * scale, cy - (pa[1] + bob) * scale],
          [fx + pb[0] * scale, cy - (pb[1] + bob) * scale],
          [fx + pc[0] * scale, cy - (pc[1] + bob) * scale],
        ],
      });
    }
    proj.sort((x, y) => x.z - y.z);
    targetCtx.lineWidth = 0.75;
    targetCtx.lineJoin = 'round';
    for (const f of proj) {
      targetCtx.fillStyle = f.col;
      targetCtx.strokeStyle = f.col;
      targetCtx.beginPath();
      targetCtx.moveTo(f.pts[0][0], f.pts[0][1]);
      targetCtx.lineTo(f.pts[1][0], f.pts[1][1]);
      targetCtx.lineTo(f.pts[2][0], f.pts[2][1]);
      targetCtx.closePath();
      targetCtx.fill();
      targetCtx.stroke();
    }
  }

  function rr(targetCtx, x, y, w, h, r, fill, stroke, lw = 2) {
    targetCtx.beginPath();
    if (targetCtx.roundRect) targetCtx.roundRect(x, y, w, h, r);
    else targetCtx.rect(x, y, w, h);
    if (fill) { targetCtx.fillStyle = fill; targetCtx.fill(); }
    if (stroke) { targetCtx.strokeStyle = stroke; targetCtx.lineWidth = lw; targetCtx.stroke(); }
  }

  function drawReactionBubble(targetCtx, fx, fy, size, clock, doubtAmt, thinkAmt) {
    if (doubtAmt > 0.4) {
      rr(targetCtx, fx + size * 0.36, fy - size * 1.05, 22, 22, 7, '#FFC9A8', '#17151F', 2);
      targetCtx.fillStyle = '#17151F';
      targetCtx.font = '800 14px system-ui, sans-serif';
      targetCtx.fillText('?', fx + size * 0.36 + 7, fy - size * 1.05 + 16);
    } else if (thinkAmt > 0.4) {
      const ry = Math.sin(clock * 4) * 2.5;
      targetCtx.fillStyle = '#FFFFFF';
      targetCtx.strokeStyle = '#17151F';
      targetCtx.lineWidth = 1.8;
      targetCtx.beginPath();
      targetCtx.arc(fx + size * 0.38, fy - size * 0.56 + ry, 3.2, 0, Math.PI * 2);
      targetCtx.fill();
      targetCtx.stroke();
      rr(targetCtx, fx + size * 0.46, fy - size * 1.06 + ry, 30, 20, 9, '#CDBDFF', '#17151F', 2);
      targetCtx.fillStyle = '#17151F';
      [-5, 0, 5].forEach(dxDot => {
        targetCtx.beginPath();
        targetCtx.arc(fx + size * 0.46 + 15 + dxDot, fy - size * 1.06 + 10 + ry, 1.8, 0, Math.PI * 2);
        targetCtx.fill();
      });
    }
  }

  /* ---- Overlay Canvas (Top-layer Popover so Fox stays visible above <dialog> modals!) ---- */
  const cv = document.getElementById('fox-cv');
  const ctx = cv && cv.getContext ? cv.getContext('2d') : null;
  if (!ctx) return;

  let dpr = window.devicePixelRatio || 1;
  function resizeOverlay() {
    dpr = window.devicePixelRatio || 1;
    cv.width = window.innerWidth * dpr;
    cv.height = window.innerHeight * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  window.addEventListener('resize', resizeOverlay);
  resizeOverlay();

  const canPopover = typeof cv.showPopover === 'function';
  if (canPopover) cv.setAttribute('popover', 'manual');

  function raiseOverlay() {
    if (!prefs.enabled) {
      cv.style.display = 'none';
      if (canPopover) { try { if (cv.matches(':popover-open')) cv.hidePopover(); } catch {} }
      return;
    }
    cv.style.display = 'block';
    if (canPopover) {
      try {
        if (cv.matches(':popover-open')) cv.hidePopover();
        cv.showPopover();
      } catch {}
    }
  }

  // Keep fox above <dialog>.showModal() whenever Menu or any PDF Tool opens
  const mo = new MutationObserver(() => requestAnimationFrame(raiseOverlay));
  document.querySelectorAll('dialog').forEach(dlg => mo.observe(dlg, { attributes: true, attributeFilter: ['open'] }));

  /* ---- Physics & PDF Gesture Controller ---- */
  let pointerX = Math.max(120, window.innerWidth * 0.56);
  let pointerY = Math.max(120, window.innerHeight * 0.34);
  let fx = Math.max(60, pointerX - 90), fy = pointerY;
  let vx = 0, vy = 0;
  let yaw = 0.25, lean = 0, legPhase = 0, runBlend = 0, armReach = 0, tailWag = 0;
  let headYaw = 0, headPitch = 0, headRoll = 0;
  let thinkAmt = 0, doubtAmt = 0, tuckAmt = 0, flipPitch = 0, flipY = 0;

  let gesture = 'idle'; // 'idle' | 'doubt' | 'think' | 'flip' | 'happy'
  let flipClock = 0, happyUntil = 0, autoTimer = 0;

  function setGesture(next, ms = 0, force = false) {
    if (!force && !prefs.pdfReactions && next !== 'idle') return;
    clearTimeout(autoTimer);
    gesture = next;
    if (next === 'flip') flipClock = 0;
    if (ms > 0) {
      autoTimer = setTimeout(() => {
        if (gesture === next) gesture = 'idle';
      }, ms);
    }
  }

  window.addEventListener('kiln:pet', e => {
    const d = (e && e.detail) || {};
    if (d.state) setGesture(d.state, d.ms || 0, !!d.force);
  });

  window.addEventListener('pointermove', e => {
    pointerX = e.clientX;
    pointerY = e.clientY;
  }, { passive: true });

  /* ---- Pet Settings UI inside Menu (#side) ---- */
  const side = document.getElementById('side');
  const openPetBtn = document.getElementById('pet-menu-btn');
  const backPetBtn = document.getElementById('pet-back');
  const menuMain = document.getElementById('menu-main');
  const petView = document.getElementById('pet-view');
  const petBadge = document.getElementById('pet-badge');
  const petEnableEl = document.getElementById('pet-enable');
  const petReactEl = document.getElementById('pet-react');
  const petSizeEl = document.getElementById('pet-size');
  const petSizeOut = document.getElementById('pet-size-val');
  const petDistEl = document.getElementById('pet-dist');
  const petDistOut = document.getElementById('pet-dist-val');
  const previewCv = document.getElementById('pet-preview');
  const previewCtx = previewCv && previewCv.getContext ? previewCv.getContext('2d') : null;

  function showMenuPane(showPet) {
    if (!menuMain || !petView) return;
    menuMain.hidden = !!showPet;
    petView.hidden = !showPet;
    if (side) side.scrollTop = 0;
  }

  function syncSettingsUI() {
    if (petBadge) petBadge.textContent = prefs.enabled ? '3D Origami Fox \u2022 On' : 'Off';
    if (petEnableEl) petEnableEl.checked = !!prefs.enabled;
    if (petReactEl) petReactEl.checked = !!prefs.pdfReactions;
    if (petSizeEl) petSizeEl.value = String(prefs.size);
    if (petSizeOut) petSizeOut.textContent = `${prefs.size}px`;
    if (petDistEl) petDistEl.value = String(prefs.stopDist);
    if (petDistOut) petDistOut.textContent = `${prefs.stopDist}px`;
    raiseOverlay();
  }

  if (openPetBtn) openPetBtn.addEventListener('click', () => showMenuPane(true));
  if (backPetBtn) backPetBtn.addEventListener('click', () => showMenuPane(false));
  if (side) side.addEventListener('close', () => showMenuPane(false));

  if (petEnableEl) petEnableEl.onchange = () => { prefs.enabled = petEnableEl.checked; savePrefs(); syncSettingsUI(); };
  if (petReactEl) petReactEl.onchange = () => { prefs.pdfReactions = petReactEl.checked; savePrefs(); if (!prefs.pdfReactions) setGesture('idle', 0, true); };
  if (petSizeEl) petSizeEl.oninput = () => { prefs.size = Number(petSizeEl.value); savePrefs(); syncSettingsUI(); };
  if (petDistEl) petDistEl.oninput = () => { prefs.stopDist = Number(petDistEl.value); savePrefs(); syncSettingsUI(); };

  document.querySelectorAll('[data-pet-test]').forEach(btn => {
    btn.addEventListener('click', () => {
      const mode = btn.getAttribute('data-pet-test');
      if (!prefs.enabled) { prefs.enabled = true; savePrefs(); syncSettingsUI(); }
      if (mode === 'doubt') setGesture('doubt', 2400, true);
      else if (mode === 'think') setGesture('think', 2600, true);
      else if (mode === 'flip') setGesture('flip', 0, true);
      else setGesture('idle', 0, true);
    });
  });

  syncSettingsUI();
  if (side && side.open) raiseOverlay();

  /* ---- Main 60fps Animation Loop ---- */
  let last = performance.now(), clock = 0;
  function tick(now) {
    const dt = Math.min(0.033, (now - last) / 1000);
    last = now;
    clock += dt;

    const isDoubt = (gesture === 'doubt');
    const isThink = (gesture === 'think');
    const isFlip = (gesture === 'flip');
    const isHappy = (gesture === 'happy' && now < happyUntil);

    doubtAmt += ((isDoubt ? 1 : 0) - doubtAmt) * Math.min(1, dt * 10);
    thinkAmt += ((isThink ? 1 : 0) - thinkAmt) * Math.min(1, dt * 10);

    flipPitch = 0; flipY = 0;
    let tuckTarget = 0;
    if (isFlip) {
      flipClock += dt;
      const u = flipClock / 1.2;
      if (u < 0.14) {
        flipY = -0.06 * Math.sin((u / 0.14) * Math.PI);
        tuckTarget = 0.4;
      } else if (u < 0.86) {
        const fu = (u - 0.14) / 0.72;
        flipY = 1.2 * Math.sin(fu * Math.PI);
        flipPitch = -fu * 2 * Math.PI;
        tuckTarget = Math.sin(fu * Math.PI);
      } else if (u < 1.0) {
        const lu = (u - 0.86) / 0.14;
        flipY = -0.05 * Math.sin(lu * Math.PI);
      } else {
        gesture = 'happy';
        happyUntil = now + 2200;
      }
    }
    tuckAmt += (tuckTarget - tuckAmt) * Math.min(1, dt * 16);

    if (prefs.enabled) {
      const dx = pointerX - fx, dy = pointerY - fy, dist = Math.hypot(dx, dy);
      const ux = dist > 1e-4 ? dx / dist : 1, uy = dist > 1e-4 ? dy / dist : 0;
      const td = Math.max(0, dist - prefs.stopDist);
      const tx = fx + ux * td, ty = fy + uy * td;

      // Critically damped spring for smooth, zero-friction pursuit
      vx += ((tx - fx) * 90 - vx * 17.8) * dt;
      vy += ((ty - fy) * 90 - vy * 17.8) * dt;
      fx += vx * dt; fy += vy * dt;

      const speed = Math.hypot(vx, vy);
      runBlend += (clamp((speed - 8) / 140, 0, 1) - runBlend) * Math.min(1, dt * 12);

      const tYaw = runBlend > 0.15 ? (vx >= 0 ? 1.15 : -1.15) * clamp(Math.abs(vx) / 80, 0.35, 1) : clamp(dx / 160, -0.48, 0.48);
      yaw += (tYaw - yaw) * Math.min(1, dt * 8);
      const tHy = clamp((dx / 190) - yaw * 0.25, -0.42, 0.42) * (1 - runBlend * 0.6);
      const tHp = isDoubt ? 0.08 : (isThink ? -0.18 : clamp(-dy / 240, -0.25, 0.25));
      const tHr = isDoubt ? 0.34 : (isThink ? -0.10 * Math.sin(clock * 2.4) : 0);
      headYaw += (tHy - headYaw) * Math.min(1, dt * 9);
      headPitch += (tHp - headPitch) * Math.min(1, dt * 9);
      headRoll += (tHr - headRoll) * Math.min(1, dt * 10);

      legPhase += dt * (2.2 + speed * 0.05);
      armReach += (clamp((runBlend - 0.12) / 0.55, 0, 1) - armReach) * Math.min(1, dt * 10);
      const bob = 0.06 * Math.abs(Math.sin(legPhase)) * runBlend + 0.015 * Math.sin(clock * 2.5) * (1 - runBlend) + flipY;
      lean += (clamp(-vx * 0.00055, -0.20, 0.20) + (0.04 * Math.sin(clock * 2.1) * (1 - runBlend)) - lean) * Math.min(1, dt * 10);
      tailWag += dt * (isHappy ? 7.0 : 3.0 + speed * 0.035);

      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
      const shW = Math.max(7, (prefs.size * 0.42) - bob * 14);
      ctx.fillStyle = `rgba(23,21,31,${Math.max(0.05, 0.17 - flipY * 0.1)})`;
      ctx.beginPath();
      ctx.ellipse(fx, fy + prefs.size * 0.34, shW, 5, 0, 0, Math.PI * 2);
      ctx.fill();

      drawOrigamiFox(ctx, fx, fy, prefs.size, yaw, bob, lean, legPhase, runBlend, armReach, tailWag, headYaw, headPitch, headRoll, flipPitch, thinkAmt, doubtAmt, tuckAmt);
      drawReactionBubble(ctx, fx, fy, prefs.size, clock, doubtAmt, thinkAmt);
    } else {
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    }

    // Live animated preview card inside Menu -> Pet settings (whenever Pet settings is visible)
    if (previewCtx && side && side.open && petView && !petView.hidden) {
      const pw = previewCv.width, ph = previewCv.height;
      previewCtx.clearRect(0, 0, pw, ph);
      const pYaw = isFlip || isDoubt || isThink ? 0.22 : Math.sin(clock * 1.1) * 0.38;
      const pBob = 0.015 * Math.sin(clock * 2.5) + flipY;
      const pHeadRoll = isDoubt ? 0.34 : (isThink ? -0.10 * Math.sin(clock * 2.4) : 0);
      const pHeadPitch = isDoubt ? 0.08 : (isThink ? -0.18 : 0.04 * Math.sin(clock * 1.7));
      drawOrigamiFox(previewCtx, pw * 0.5, ph * 0.56, 56, pYaw, pBob, 0, clock * 2.2, 0, 0, clock * 3.5, 0.06, pHeadPitch, pHeadRoll, flipPitch, thinkAmt, doubtAmt, tuckAmt);
      drawReactionBubble(previewCtx, pw * 0.5, ph * 0.56, 54, clock, doubtAmt, thinkAmt);
    }

    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
})();

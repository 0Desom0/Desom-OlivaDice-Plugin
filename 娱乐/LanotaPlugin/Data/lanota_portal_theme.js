/* 调律诗篇 (Lanota) 白天模式图片页装饰模块
   晶矿 SVG、三色圆章、Tune 调律盘矢量几何与 OlivOS themes/lanota/theme.js 逐字一致；
   静态排布星盘与晶屑，保证无头浏览器截图时所有细节完整可见。 */
(window.LnTheme = (() => {
  const SVG_NS = 'http://www.w3.org/2000/svg';
  let gradientCounter = 0;

  const CARD_CRYSTALS = [
    { key: 'blue', hi: '#d6f5ff', mid: '#3eaef0', deep: '#165aa8', rim: '#eefbff' },
    { key: 'purple', hi: '#f3e6ff', mid: '#b584f7', deep: '#5a2d9c', rim: '#faf4ff' },
    { key: 'red', hi: '#ffd2d9', mid: '#f04a5e', deep: '#991828', rim: '#fff0f2' },
    { key: 'green', hi: '#d8ffe0', mid: '#44c774', deep: '#186e3b', rim: '#f2fff5' },
  ];

  function svgEl(tag, attrs = {}) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [key, value] of Object.entries(attrs)) {
      node.setAttribute(key, String(value));
    }
    return node;
  }

  function createCrystalSvg(spec, width = 20, height = 26) {
    gradientCounter += 1;
    const gradId = `ln-ng-${spec.key}-${gradientCounter}`;
    const svg = svgEl('svg', {
      class: 'ln-crystal-svg',
      width,
      height,
      viewBox: '0 0 28 36',
      preserveAspectRatio: 'xMidYMid meet',
      fill: 'none',
      'aria-hidden': 'true',
      focusable: 'false',
    });

    const defs = svgEl('defs');
    const grad = svgEl('linearGradient', {
      id: gradId,
      x1: '5',
      y1: '2',
      x2: '23',
      y2: '34',
      gradientUnits: 'userSpaceOnUse',
    });
    grad.append(
      svgEl('stop', { offset: '0%', 'stop-color': spec.hi }),
      svgEl('stop', { offset: '52%', 'stop-color': spec.mid }),
      svgEl('stop', { offset: '100%', 'stop-color': spec.deep }),
    );
    defs.append(grad);
    svg.append(defs);

    svg.append(
      svgEl('polygon', {
        points: '14,1.5 23.5,10 22,25.5 14,34.5 6,25.5 4.5,10',
        fill: `url(#${gradId})`,
        stroke: spec.rim,
        'stroke-width': '1.2',
        'stroke-linejoin': 'round',
      }),
      svgEl('polygon', {
        points: '14,1.5 14,12 4.5,10',
        fill: '#ffffff',
        opacity: '0.72',
      }),
      svgEl('polygon', {
        points: '14,1.5 23.5,10 14,12',
        fill: spec.hi,
        opacity: '0.58',
      }),
      svgEl('polygon', {
        points: '4.5,10 10.2,13.5 10.6,24.5 6,25.5',
        fill: '#ffffff',
        opacity: '0.46',
      }),
      svgEl('polygon', {
        points: '14,12 18.2,13.8 17.8,24.2 14,26.8 10.6,24.5 10.2,13.5',
        fill: spec.hi,
        opacity: '0.34',
      }),
      svgEl('polygon', {
        points: '23.5,10 22,25.5 17.8,24.2 18.2,13.8',
        fill: spec.deep,
        opacity: '0.52',
      }),
      svgEl('polygon', {
        points: '6,25.5 14,26.8 14,34.5',
        fill: spec.mid,
        opacity: '0.55',
      }),
      svgEl('polygon', {
        points: '22,25.5 14,34.5 14,26.8',
        fill: spec.deep,
        opacity: '0.74',
      }),
      svgEl('path', {
        d: 'M14,2 L14,12 M14,12 L10.2,13.5 L10.6,24.5 L14,26.8 L17.8,24.2 L18.2,13.8 Z'
          + ' M4.8,10.2 L10.2,13.5 M23.2,10.2 L18.2,13.8 M14,26.8 L14,34',
        stroke: '#ffffff',
        'stroke-opacity': '0.78',
        'stroke-width': '0.75',
        'stroke-linejoin': 'round',
      }),
      svgEl('path', {
        d: 'M10.5,5.2 L11.2,7.2 L13.2,7.9 L11.2,8.6 L10.5,10.6 L9.8,8.6 L7.8,7.9 L9.8,7.2 Z',
        fill: '#ffffff',
        opacity: '0.92',
      }),
    );
    return svg;
  }

  function createCrestSvg(size = 28) {
    const svg = svgEl('svg', {
      class: 'ln-crest-svg',
      width: size,
      height: size,
      viewBox: '0 0 36 36',
      preserveAspectRatio: 'xMidYMid meet',
      fill: 'none',
      'aria-hidden': 'true',
      focusable: 'false',
    });

    const cluster = [
      {
        tx: 11.1,
        ty: 21.6,
        rot: -20,
        body: '0,-10 4.5,-4 4,5 0,10 -4,5 -4.5,-4',
        hiFacet: '0,-10 0,0 -4.5,-4',
        shadeFacet: '4.5,-4 4,5 0,10 0,0',
        fill: '#32a4f0',
        stroke: '#e4f7ff',
        shade: '#13529c',
      },
      {
        tx: 18.1,
        ty: 14.1,
        rot: -5,
        body: '0,-9.5 4.2,-3.8 3.8,4.6 0,9.5 -3.8,4.6 -4.2,-3.8',
        hiFacet: '0,-9.5 0,0 -4.2,-3.8',
        shadeFacet: '4.2,-3.8 3.8,4.6 0,9.5 0,0',
        fill: '#f03f52',
        stroke: '#ffe5e8',
        shade: '#991422',
      },
      {
        tx: 25.1,
        ty: 22.6,
        rot: 24,
        body: '0,-9.5 4.2,-3.8 3.8,4.6 0,9.5 -3.8,4.6 -4.2,-3.8',
        hiFacet: '0,-9.5 0,0 -4.2,-3.8',
        shadeFacet: '4.2,-3.8 3.8,4.6 0,9.5 0,0',
        fill: '#46c96e',
        stroke: '#eaffef',
        shade: '#186934',
      },
    ];

    for (const item of cluster) {
      const g = svgEl('g', { transform: `translate(${item.tx}, ${item.ty}) rotate(${item.rot})` });
      g.append(
        svgEl('polygon', {
          points: item.body,
          fill: item.fill,
          stroke: item.stroke,
          'stroke-width': '0.75',
          'stroke-linejoin': 'round',
        }),
        svgEl('polygon', {
          points: item.hiFacet,
          fill: '#ffffff',
          opacity: '0.75',
        }),
        svgEl('polygon', {
          points: item.shadeFacet,
          fill: item.shade,
          opacity: '0.6',
        }),
      );
      svg.append(g);
    }

    svg.append(
      svgEl('path', {
        d: 'M27.6,9.6 L28.2,11.2 L29.8,11.8 L28.2,12.4 L27.6,14 L27,12.4 L25.4,11.8 L27,11.2 Z',
        fill: '#ffffff',
      }),
      svgEl('circle', {
        cx: '9.1',
        cy: '10.1',
        r: '0.9',
        fill: '#ffffff',
        opacity: '0.85',
      }),
    );

    return svg;
  }

  function createCrestMedallion(svgSize = 22) {
    const badge = document.createElement('span');
    badge.className = 'ln-crest';
    badge.setAttribute('aria-hidden', 'true');
    badge.title = '调律诗篇';
    badge.append(createCrestSvg(svgSize));
    return badge;
  }

  const CRYSTAL_ALIASES = {
    blue: 'blue', purple: 'purple', red: 'red', green: 'green',
    whisper: 'blue', acoustic: 'green', ultra: 'red', master: 'purple',
  };

  function createCrystalMedallion(colorKey = 'blue') {
    const key = CRYSTAL_ALIASES[String(colorKey || 'blue').toLowerCase()] || 'blue';
    const spec = CARD_CRYSTALS.find(item => item.key === key) || CARD_CRYSTALS[0];
    const badge = document.createElement('span');
    badge.className = 'ln-card-crystal';
    badge.dataset.lnCrystal = spec.key;
    badge.setAttribute('aria-hidden', 'true');
    badge.append(createCrystalSvg(spec, 20, 26));
    return badge;
  }

  const LANOTA_NOTALIUM_RUNES = [
    'M-4,-5 L4,5 M4,-5 L-4,5 M-4,-5 L-4,-1.5',
    'M0,-5 A4.2,4.2 0 1,0 0,3.4 A4.2,4.2 0 1,0 0,-5 M0,3.4 L0,6',
    'M-4.2,-4.5 L4.2,-4.5 M0,-4.5 A3.4,3.4 0 1,0 0,4.5 A3.4,3.4 0 1,0 0,-4.5',
    'M-4.2,-5 L0,5 L4.2,-5 M-2.8,0 L2.8,0',
    'M-4.2,5 L0,-4.5 L4.2,5 M-3.6,-1.6 L3.6,-1.6 M0,-6.6 L0,-5.8',
    'M0,-4.8 A3.4,3.4 0 1,0 0,2 A3.4,3.4 0 1,0 0,-4.8 M-4,5 L0,2.8 L4,5',
    'M0,-5 L4.4,0 L0,5 L-4.4,0 Z M-3.8,0 L3.8,0',
    'M-3.6,-5 L-3.6,5 M3.6,-5 L3.6,5 M-3.6,-5 L3.6,5',
    'M-4.4,-4.8 L4.4,-4.8 M0,-4.8 A3.6,3.6 0 1,0 0,3.8 A3.6,3.6 0 1,0 0,-4.8',
    'M0,-5 L4.4,0 L0,5 L-4.4,0 Z M-3.8,0 L3.8,0',
    'M-4,-5 L4,5 M4,-5 L-4,5',
    'M-3.5,-5 L-3.5,5 M0.8,-5 L0.8,5 M-3.5,0.5 L0.8,-2.8 M4,-5 L4,5',
  ];

  const LANOTA_TUNE_RUNES = [
    'M0,-5.2 A4.2,4.2 0 1,0 0,3.2 A4.2,4.2 0 1,0 0,-5.2 M-4.2,-5.2 L4.2,-5.2',
    'M0,-5.5 L4.6,0 L0,5.5 L-4.6,0 Z M-4.2,0 L4.2,0',
    'M-4.2,-5.2 L4.2,5.2 M4.2,-5.2 L-4.2,5.2 M-4.2,0 L4.2,0',
    'M-4,-5 L-4,5 L0,1.5 L4,5 L4,-5',
  ];

  function platePolar(r, deg) {
    const rad = (deg * Math.PI) / 180;
    return [
      Number((300 + r * Math.sin(rad)).toFixed(1)),
      Number((300 - r * Math.cos(rad)).toFixed(1)),
    ];
  }

  function plateBezelArcD(r, startDeg, endDeg) {
    const [x1, y1] = platePolar(r, startDeg);
    const [x2, y2] = platePolar(r, endDeg);
    const largeArc = Math.abs(endDeg - startDeg) > 180 ? 1 : 0;
    const sweep = endDeg >= startDeg ? 1 : 0;
    return `M${x1},${y1} A${r},${r} 0 ${largeArc},${sweep} ${x2},${y2}`;
  }

  function appendPlateGlyph(parent, x, y, rotDeg, pathD, scale = 1) {
    const g = svgEl('g', {
      transform: `translate(${x.toFixed(1)}, ${y.toFixed(1)}) rotate(${rotDeg.toFixed(1)}) scale(${scale})`,
    });
    g.append(svgEl('path', {
      d: pathD,
      stroke: 'currentColor',
      'stroke-width': '1.35',
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      fill: 'none',
    }));
    parent.append(g);
  }

  function buildSharedBezelGroup() {
    const bezel = svgEl('g', {
      stroke: 'currentColor',
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      fill: 'none',
    });

    // 外圈、表圈内环、明亮判定圆环与内侧细倒角线
    bezel.append(
      svgEl('circle', { cx: '300', cy: '300', r: '297', 'stroke-width': '2.4' }),
      svgEl('circle', { cx: '300', cy: '300', r: '274', 'stroke-width': '1.8' }),
      svgEl('circle', { cx: '300', cy: '300', r: '260', 'stroke-width': '3.2' }),
      svgEl('circle', { cx: '300', cy: '300', r: '256.5', 'stroke-width': '0.9', opacity: '0.58' }),
    );

    // 12 枚等距（每 30°）内指菱形星标指针，穿入判定环至 r=248
    for (let i = 0; i < 12; i += 1) {
      const ptr = svgEl('g', { transform: `rotate(${i * 30} 300 300)` });
      ptr.append(
        svgEl('path', {
          d: 'M300,2 L310.5,9 Q304.2,24 300,52 Q295.8,24 289.5,9 Z',
          'stroke-width': '1.65',
        }),
        svgEl('path', {
          d: 'M300,14 L300,49',
          'stroke-width': '0.8',
          opacity: '0.72',
        }),
        svgEl('path', {
          d: 'M300,6.2 L302.8,10 L300,13.8 L297.2,10 Z',
          fill: 'currentColor',
          stroke: 'none',
          opacity: '0.88',
        }),
      );
      bezel.append(ptr);
    }

    // 12 段各不相同的官方外环星象/符文花纹（顺时针自 11–12 点起）
    const motifs = svgEl('g', { 'stroke-width': '1.35', opacity: '0.92' });

    // 1. 11–12 点 (330°–360°)：升起半日与 11 道放射日光 + 左侧斜交横条
    const [sunX, sunY] = platePolar(274, 344.5);
    const sunG = svgEl('g', { transform: `translate(${sunX}, ${sunY}) rotate(344.5)` });
    sunG.append(
      svgEl('path', { d: 'M-11,0 A11,11 0 0,1 11,0', 'stroke-width': '1.6' }),
      svgEl('path', { d: 'M-16,0 A16,16 0 0,1 16,0', 'stroke-width': '1.1', opacity: '0.82' }),
    );
    for (let k = 0; k < 11; k += 1) {
      const a = ((-78 + k * 15.6) * Math.PI) / 180;
      const sx1 = (16 * Math.sin(a)).toFixed(1);
      const sy1 = (-16 * Math.cos(a)).toFixed(1);
      const len = 22.5 / Math.max(0.35, Math.cos(a * 0.82));
      const sx2 = (Math.min(46, len) * Math.sin(a)).toFixed(1);
      const sy2 = (-Math.min(22, Math.abs(len * Math.cos(a)))).toFixed(1);
      sunG.append(svgEl('line', { x1: sx1, y1: sy1, x2: sx2, y2: sy2, 'stroke-width': '1.25' }));
    }
    motifs.append(sunG);
    motifs.append(
      svgEl('path', { d: plateBezelArcD(282, 331.5, 336.5), 'stroke-width': '1.1' }),
      svgEl('path', { d: plateBezelArcD(289, 331.5, 336.5), 'stroke-width': '1.1' }),
    );

    // 2. 12–1 点 (0°–30°)：纤细 Lanota 钩状符文
    const [m2x, m2y] = platePolar(285.5, 14.5);
    appendPlateGlyph(motifs, m2x, m2y, 14.5, 'M-4,-5 L3.5,-5 L-3.5,3 L4,5 M0,-7.5 L0,-6.8', 0.95);

    // 3. 1–2 点 (30°–60°)：中央双环星月 + 两侧交错编织网格与星点
    const [m3x, m3y] = platePolar(285.5, 45);
    motifs.append(
      svgEl('circle', { cx: m3x, cy: m3y, r: '8.2', 'stroke-width': '1.5' }),
      svgEl('circle', { cx: m3x, cy: m3y, r: '5.1', 'stroke-width': '1.0' }),
    );
    for (const dDot of [41.2, 42.3, 47.7, 48.8]) {
      const [dx, dy] = platePolar(285.5, dDot);
      motifs.append(svgEl('circle', { cx: dx, cy: dy, r: '1.1', fill: 'currentColor', stroke: 'none' }));
    }
    for (const [a0, a1] of [[32.5, 40.2], [49.8, 57.5]]) {
      motifs.append(
        svgEl('path', { d: plateBezelArcD(280.5, a0, a1), 'stroke-width': '1.15' }),
        svgEl('path', { d: plateBezelArcD(290.5, a0, a1), 'stroke-width': '1.15' }),
      );
      for (let s = 0; s < 3; s += 1) {
        const degA = a0 + 1.1 + s * 2.2;
        const [p1x, p1y] = platePolar(276.5, degA);
        const [p2x, p2y] = platePolar(294.5, degA + 1.8);
        motifs.append(svgEl('line', { x1: p1x, y1: p1y, x2: p2x, y2: p2y, 'stroke-width': '1.15' }));
      }
    }

    // 4. 2–3 点 (60°–90°)：水平中分菱形符文
    const [m4x, m4y] = platePolar(285.5, 75);
    appendPlateGlyph(motifs, m4x, m4y, 75, 'M0,-6.5 L5.5,0 L0,6.5 L-5.5,0 Z M-5.5,0 L5.5,0', 1);

    // 5. 3–4 点 (90°–120°)：八芒星芒 + 两侧四芒小星 + 双轨梯格
    const [m5x, m5y] = platePolar(285.5, 105);
    const starG = svgEl('g', { transform: `translate(${m5x}, ${m5y}) rotate(105)` });
    starG.append(svgEl('path', {
      d: 'M0,-8 L1.8,-2.2 L7.5,-3 L2.6,0.4 L7.5,3.8 L1.8,2.4 L0,8 L-1.8,2.4 L-7.5,3.8 L-2.6,0.4 L-7.5,-3 L-1.8,-2.2 Z',
      'stroke-width': '1.2',
    }));
    motifs.append(starG);
    for (const dSp of [99.8, 110.2]) {
      const [sx, sy] = platePolar(285.5, dSp);
      appendPlateGlyph(motifs, sx, sy, dSp, 'M0,-4.2 L0,4.2 M-4.2,0 L4.2,0', 0.9);
    }
    for (const [a0, a1] of [[92.2, 97.6], [112.4, 117.8]]) {
      motifs.append(
        svgEl('path', { d: plateBezelArcD(281.5, a0, a1), 'stroke-width': '1.2' }),
        svgEl('path', { d: plateBezelArcD(289.5, a0, a1), 'stroke-width': '1.2' }),
      );
      for (let s = 0; s < 3; s += 1) {
        const degR = a0 + 0.9 + s * 1.8;
        const [r1x, r1y] = platePolar(276.5, degR);
        const [r2x, r2y] = platePolar(294.5, degR);
        motifs.append(svgEl('line', { x1: r1x, y1: r1y, x2: r2x, y2: r2y, 'stroke-width': '1.15' }));
      }
    }

    // 6. 4–5 点 (120°–150°)：空心圆月环
    const [m6x, m6y] = platePolar(285.5, 135);
    motifs.append(svgEl('circle', { cx: m6x, cy: m6y, r: '7.4', 'stroke-width': '1.5' }));

    // 7. 5–6 点 (150°–180°)：羽状斜梳曲线过渡为三道流波纹
    for (let s = 0; s < 8; s += 1) {
      const d1 = 152.5 + s * 1.75;
      const [x1, y1] = platePolar(276, d1);
      const [cx, cy] = platePolar(286, d1 + 2.2);
      const [x2, y2] = platePolar(295, d1 + 4.4);
      motifs.append(svgEl('path', { d: `M${x1},${y1} Q${cx},${cy} ${x2},${y2}`, 'stroke-width': '1.25' }));
    }
    for (const [rw, dStart, dEnd] of [[280, 166.5, 178], [285.5, 168, 178.5], [291, 169.5, 178]]) {
      motifs.append(svgEl('path', { d: plateBezelArcD(rw, dStart, dEnd), 'stroke-width': '1.2' }));
    }

    // 8. 6–7 点 (180°–210°)：中分菱形符文
    const [m8x, m8y] = platePolar(285.5, 194.5);
    appendPlateGlyph(motifs, m8x, m8y, 194.5, 'M0,-6.5 L5.5,0 L0,6.5 L-5.5,0 Z M-5.5,0 L5.5,0', 1);

    // 9. 7–8 点 (210°–240°)：流云卷波 + 11 道细斜刻度齿
    motifs.append(
      svgEl('path', { d: plateBezelArcD(291.5, 212, 224.5), 'stroke-width': '1.35' }),
      svgEl('path', { d: plateBezelArcD(286, 213.5, 226), 'stroke-width': '1.35' }),
      svgEl('path', { d: plateBezelArcD(280.5, 215, 223.5), 'stroke-width': '1.25' }),
    );
    for (let s = 0; s < 11; s += 1) {
      const d1 = 227 + s * 1.02;
      const [x1, y1] = platePolar(275.5, d1);
      const [x2, y2] = platePolar(284.5, d1 + 1.1);
      motifs.append(svgEl('line', { x1, y1, x2, y2, 'stroke-width': '1.1' }));
    }

    // 10. 8–9 点 (240°–270°)：双纵轨与双横杠记号
    motifs.append(
      svgEl('path', { d: plateBezelArcD(281, 250, 259), 'stroke-width': '1.05', opacity: '0.78' }),
      svgEl('path', { d: plateBezelArcD(290, 250, 259), 'stroke-width': '1.05', opacity: '0.78' }),
    );
    for (const dBar of [253.2, 255.8]) {
      const [b1x, b1y] = platePolar(276, dBar);
      const [b2x, b2y] = platePolar(295, dBar);
      motifs.append(svgEl('line', { x1: b1x, y1: b1y, x2: b2x, y2: b2y, 'stroke-width': '1.4' }));
    }

    // 11. 9–10 点 (270°–300°)：三道平行轨线 + 三组星历折枝符文
    for (const rr of [279, 285.5, 291.5]) {
      motifs.append(svgEl('path', { d: plateBezelArcD(rr, 272.2, 281.5), 'stroke-width': '1.2' }));
    }
    const [m11ax, m11ay] = platePolar(285.5, 285.5);
    const [m11bx, m11by] = platePolar(285.5, 291.5);
    const [m11cx, m11cy] = platePolar(285.5, 296.5);
    appendPlateGlyph(motifs, m11ax, m11ay, 285.5, 'M-4,-5 L4,5 M0,-5 L0,5 M-4,0 L3,-3', 0.95);
    appendPlateGlyph(motifs, m11bx, m11by, 291.5, 'M-3.5,-5 L3.5,-5 L-2,5 M-4,0 L4,0', 0.95);
    appendPlateGlyph(motifs, m11cx, m11cy, 296.5, 'M-4,-4 L4,-4 M-2,-4 L3,5 M-4,2 L2,2', 0.9);

    // 12. 10–11 点 (300°–330°)：折线 W/M 符文
    const [m12x, m12y] = platePolar(285.5, 314.5);
    appendPlateGlyph(motifs, m12x, m12y, 314.5, 'M-5,-4 L-2.5,5 L0,-1 L2.5,5 L5,-4', 0.95);

    bezel.append(motifs);
    return bezel;
  }

  function buildSharedHubGroup() {
    const hub = svgEl('g', {
      stroke: 'currentColor',
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      fill: 'none',
    });

    // 16 齿等距梯形中央齿轮轮廓（每 22.5° 一齿，0°/90°/180°/270° 正中对齐）
    const gearPts = [];
    for (let i = 0; i < 16; i += 1) {
      const base = i * 22.5;
      gearPts.push(
        platePolar(46, base - 6.0),
        platePolar(53, base - 4.7),
        platePolar(53, base + 4.7),
        platePolar(46, base + 6.0),
      );
    }
    const gearD = gearPts
      .map(([x, y], idx) => `${idx === 0 ? 'M' : 'L'}${x},${y}`)
      .join(' ') + ' Z';

    hub.append(
      svgEl('path', { d: gearD, 'stroke-width': '2.1' }),
      svgEl('circle', { cx: '300', cy: '300', r: '42.5', 'stroke-width': '1.45' }),
      svgEl('circle', { cx: '300', cy: '300', r: '37.5', 'stroke-width': '1.1', opacity: '0.78' }),
      // 中央手写体 Z 徽记与上下双点
      svgEl('path', {
        d: 'M286.5,291.5 C287.2,281.5 299.5,281.2 312.5,285.2 L287.5,314.8 C300.5,318.8 312.8,318.5 313.5,308.5',
        'stroke-width': '2.35',
      }),
      svgEl('circle', { cx: '300', cy: '274.2', r: '2.1', fill: 'currentColor', stroke: 'none' }),
      svgEl('circle', { cx: '300', cy: '325.8', r: '2.1', fill: 'currentColor', stroke: 'none' }),
    );
    return hub;
  }

  function appendTuneInterior(interior) {
    // 1:1 调律蓝盘 (Tune) 内部天文星盘弧线（全几何圆弧，精确相交于 10 点位与左上行星圆）
    const arcs = [
      // A. 左上行星圆 + 细内伴线
      { tag: 'circle', attrs: { cx: '131', cy: '223', r: '78.5', 'stroke-width': '2.7' } },
      { tag: 'circle', attrs: { cx: '131', cy: '223', r: '75.3', 'stroke-width': '0.9', opacity: '0.52' } },
      // B. 偏心行星外光环圆
      { tag: 'circle', attrs: { cx: '149.5', cy: '234.4', r: '101', 'stroke-width': '2.35' } },
      // C. 右上至左下宏大扫弧（顶部 393.3,58.9 -> 左上行星圆 186.5,278.5）+ 细伴线
      { tag: 'path', attrs: { d: 'M393.3,58.9 A240.8,240.8 0 0,1 186.5,278.5', 'stroke-width': '2.6' } },
      { tag: 'path', attrs: { d: 'M390.2,58.1 A237.6,237.6 0 0,1 184.4,275.8', 'stroke-width': '0.9', opacity: '0.52' } },
      // D. 左上竖弧（顶部 212.7,56.7 -> 行星圆 184.8,165.8）
      { tag: 'path', attrs: { d: 'M212.7,56.7 A92.9,92.9 0 0,1 184.8,165.8', 'stroke-width': '2.2' } },
      // E. 左上斜切短弧（132.0,103.6 -> 147.4,146.2）
      { tag: 'path', attrs: { d: 'M132.0,103.6 A45.7,45.7 0 0,1 147.4,146.2', 'stroke-width': '2.0' } },
      // F. 宏大下天际扫弧（右缘 551.6,240.5 绕过轴心下方 -> 行星圆 133.3,301.5）+ 细伴线
      { tag: 'path', attrs: { d: 'M551.6,240.5 A250.2,250.2 0 0,1 133.3,301.5', 'stroke-width': '2.7' } },
      { tag: 'path', attrs: { d: 'M548.8,238.4 A247.0,247.0 0 0,1 135.4,299.1', 'stroke-width': '0.9', opacity: '0.52' } },
      // G. 左下符文带扫弧（下缘 288.5,558.2 -> 行星圆 99.3,294.8）
      { tag: 'path', attrs: { d: 'M288.5,558.2 A364.2,364.2 0 0,1 99.3,294.8', 'stroke-width': '2.25' } },
      // H. 左侧八点半月牙斜切弧（外环 67.5,291 -> 左缘 45.5,340）
      { tag: 'path', attrs: { d: 'M67.5,291 A95,95 0 0,0 45.5,340', 'stroke-width': '2.0' } },
    ];
    for (const item of arcs) {
      interior.append(svgEl(item.tag, item.attrs));
    }

    // 12 枚沿左下 G 弧排列的 Notalium Tuner 铭文
    const runeAngles = [160.2, 157.3, 154.5, 151.6, 148.8, 145.9, 143.1, 140.2, 136.0, 133.1, 130.2, 127.3];
    const runeGroup = svgEl('g', { opacity: '0.88' });
    runeAngles.forEach((deg, idx) => {
      const rad = (deg * Math.PI) / 180;
      const gx = 458.8 + 347 * Math.cos(rad);
      const gy = 236.3 + 347 * Math.sin(rad);
      appendPlateGlyph(runeGroup, gx, gy, deg - 90, LANOTA_NOTALIUM_RUNES[idx], 1.05);
    });

    // 4 枚沿右下 F 弧上方排列的 Tune 铭文
    [52.5, 46.2, 40.0, 33.8].forEach((deg, idx) => {
      const rad = (deg * Math.PI) / 180;
      const gx = 323.1 + 232 * Math.cos(rad);
      const gy = 138.5 + 232 * Math.sin(rad);
      appendPlateGlyph(runeGroup, gx, gy, deg - 90, LANOTA_TUNE_RUNES[idx], 1.25);
    });
    interior.append(runeGroup);

    // 稀疏星尘点缀（保持纯线条极简质感）
    const stars = [
      [112, 198, 2.0], [148, 178, 1.5], [164, 232, 1.8], [92, 248, 1.4], [126, 268, 2.1],
      [352, 212, 1.9], [386, 244, 2.2], [412, 268, 1.5], [374, 276, 1.6], [426, 214, 1.9],
      [458, 192, 1.4], [398, 176, 1.7], [344, 332, 1.8], [262, 344, 1.5], [408, 424, 1.9],
      [318, 456, 2.1], [236, 444, 1.4], [462, 386, 1.7], [308, 152, 1.6], [266, 118, 1.5],
    ];
    for (const [sx, sy, sr] of stars) {
      interior.append(svgEl('circle', {
        cx: sx, cy: sy, r: sr, fill: 'currentColor', stroke: 'none', opacity: '0.46',
      }));
    }
  }

  function createTunerPlateMask() {
    const clipId = 'ln-plate-clip';
    const maskId = 'ln-plate-mask';
    const svg = svgEl('svg', { viewBox: '0 0 600 600', fill: 'none' });

    const defs = svgEl('defs');
    const clip = svgEl('clipPath', { id: clipId });
    clip.append(svgEl('circle', { cx: '300', cy: '300', r: '258.5' }));
    const mask = svgEl('mask', { id: maskId });
    mask.append(
      svgEl('rect', { x: '0', y: '0', width: '600', height: '600', fill: '#ffffff' }),
      svgEl('circle', { cx: '300', cy: '300', r: '52.5', fill: '#000000' }),
    );
    defs.append(clip, mask);
    svg.append(defs);

    const interior = svgEl('g', {
      stroke: 'currentColor',
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      fill: 'none',
      'clip-path': `url(#${clipId})`,
      mask: `url(#${maskId})`,
    });
    appendTuneInterior(interior);

    svg.append(interior, buildSharedBezelGroup(), buildSharedHubGroup());
    const data = new XMLSerializer().serializeToString(svg);
    return `url("data:image/svg+xml,${encodeURIComponent(data)}")`;
  }

  // 静态晶屑位置：沿页面纵向分布，无 CSS 动画，截图时全部处于可见不透明度。
  const ATMO_SHARDS = [
    { shard: 'blue', x: '14%', s: '14px', top: '16%' },
    { shard: 'green', x: '36%', s: '11px', top: '35%' },
    { shard: 'brass', x: '63%', s: '13px', top: '54%' },
    { shard: 'red', x: '84%', s: '12px', top: '72%' },
    { shard: 'purple', x: '72%', s: '10px', top: '88%' },
  ];

  function buildAtmosphere() {
    const layer = document.createElement('div');
    layer.className = 'ln-atmosphere';
    layer.setAttribute('aria-hidden', 'true');

    const mask = createTunerPlateMask();
    for (const corner of ['tr', 'bl']) {
      const ring = document.createElement('span');
      ring.className = `ln-atmo-ring ln-atmo-ring-${corner}`;
      ring.dataset.lnPlate = 'tune';
      ring.style.webkitMaskImage = mask;
      ring.style.maskImage = mask;
      layer.append(ring);
    }

    for (const item of ATMO_SHARDS) {
      const shard = svgEl('svg', {
        class: 'ln-atmo-shard',
        viewBox: '0 0 20 28',
        fill: 'none',
        'aria-hidden': 'true',
        focusable: 'false',
      });
      shard.dataset.lnShard = item.shard;
      shard.style.setProperty('--ln-x', item.x);
      shard.style.setProperty('--ln-s', item.s);
      shard.style.top = item.top;
      shard.append(
        svgEl('polygon', {
          points: '10,1 18,8 17,20 10,27 3,20 2,8',
          fill: 'currentColor',
        }),
        svgEl('path', {
          d: 'M10,2 L10,26 M2.5,8.5 L10,11.5 L17.5,8.5',
          stroke: '#ffffff',
          'stroke-opacity': '0.35',
          'stroke-width': '0.7',
        }),
      );
      layer.append(shard);
    }
    return layer;
  }

  function decorate(root = document) {
    root.querySelectorAll('[data-ln-crystal]:not(.ln-card-crystal)').forEach(host => {
      if (host.closest('.ln-card-crystal')) return;
      if (host.querySelector(':scope > .ln-card-crystal')) return;
      const key = host.getAttribute('data-ln-crystal');
      host.appendChild(createCrystalMedallion(key));
    });
    root.querySelectorAll('[data-ln-crest]').forEach(host => {
      if (host.querySelector(':scope > .ln-crest')) return;
      const size = Number(host.getAttribute('data-ln-crest')) || 22;
      host.appendChild(createCrestMedallion(size));
    });
  }

  function mountSheet() {
    const sheet = document.querySelector('main');
    if (sheet) {
      if (!sheet.querySelector(':scope > .ln-atmosphere')) {
        sheet.prepend(buildAtmosphere());
      }
      if (!sheet.querySelector(':scope > .ln-spine-l')) {
        const left = document.createElement('span');
        left.className = 'ln-spine ln-spine-l';
        left.setAttribute('aria-hidden', 'true');
        sheet.append(left);
      }
      if (!sheet.querySelector(':scope > .ln-spine-r')) {
        const right = document.createElement('span');
        right.className = 'ln-spine ln-spine-r';
        right.setAttribute('aria-hidden', 'true');
        sheet.append(right);
      }
    }
    decorate(document);
  }

  mountSheet();
  document.addEventListener('DOMContentLoaded', mountSheet, { once: true });

  return {
    mountSheet,
    decorate,
    createCrystalSvg,
    createCrestSvg,
    createCrestMedallion,
    createCrystalMedallion,
  };
})());

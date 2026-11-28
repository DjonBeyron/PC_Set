// gpu.js — честный GPU-бенчмарк в браузере (WebGL2): «игровая сцена» и «эффекты монтажа 4K».
// Кадры синхронизируются readPixels, поэтому FPS не ограничен вертикальной синхронизацией.
(function () {
  const yieldNow = () => new Promise(r => { const c = new MessageChannel(); c.port1.onmessage = () => r(); c.port2.postMessage(0); });
  function sh(gl, type, src) { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }
  function prog(gl, vs, fs) { const p = gl.createProgram(); gl.attachShader(p, sh(gl, gl.VERTEX_SHADER, vs)); gl.attachShader(p, sh(gl, gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); return p; }
  function stats(ft) {
    const s = ft.slice().sort((a, b) => a - b), n = s.length, avg = ft.reduce((a, b) => a + b, 0) / n;
    const w = Math.max(1, Math.floor(n / 100)); const worst = s.slice(n - w).reduce((a, b) => a + b, 0) / w;
    return { frames: n, avgFps: +(1000 / avg).toFixed(2), low1Fps: +(1000 / worst).toFixed(2), p99Ms: +s[Math.floor(n * 0.99)].toFixed(2), maxMs: +s[n - 1].toFixed(2) };
  }
  function sphere(seg) {
    const pos = [], idx = [];
    for (let y = 0; y <= seg; y++) for (let x = 0; x <= seg; x++) { const u = x / seg * 2 * Math.PI, v = y / seg * Math.PI; pos.push(Math.cos(u) * Math.sin(v), Math.cos(v), Math.sin(u) * Math.sin(v)); }
    for (let y = 0; y < seg; y++) for (let x = 0; x < seg; x++) { const a = y * (seg + 1) + x, b = a + seg + 1; idx.push(a, b, a + 1, b, b + 1, a + 1); }
    return { pos: new Float32Array(pos), idx: new Uint32Array(idx) };
  }

  async function gameScene(gl, canvas, seconds, report) {
    canvas.width = 1920; canvas.height = 1080; gl.viewport(0, 0, 1920, 1080);
    const p = prog(gl, `#version 300 es
      layout(location=0) in vec3 P; layout(location=1) in vec4 I; uniform mat4 VP; uniform float T; out vec3 N; out vec3 W;
      void main(){ vec3 w = P*I.w + I.xyz; w.y += sin(T+I.x*0.3)*0.4; N=P; W=w; gl_Position = VP*vec4(w,1.0);} `,
      `#version 300 es
      precision highp float; in vec3 N; in vec3 W; uniform float T; out vec4 o;
      float h(vec3 p){ return fract(sin(dot(p,vec3(12.9898,78.233,37.719)))*43758.5453); }
      void main(){ vec3 n=normalize(N); vec3 c=vec3(0.0);
        for(int i=0;i<8;i++){ vec3 L=normalize(vec3(sin(T+float(i)),0.6,cos(T*0.7+float(i)*1.7))); float d=max(dot(n,L),0.0);
          float s=pow(max(dot(reflect(-L,n),normalize(vec3(0.0,0.4,1.0))),0.0),24.0); c+=vec3(0.4+0.6*h(vec3(float(i))),0.5,0.7)*d*0.25+s*0.3; }
        float f=0.0; vec3 q=W*1.7; for(int i=0;i<10;i++){ f+=h(floor(q*float(i+1)))*0.1; q=q.yzx+0.37; }
        o=vec4(c*(0.6+f),1.0); }`);
    const S = sphere(24), COUNT = 700, inst = new Float32Array(COUNT * 4);
    for (let i = 0; i < COUNT; i++) { const a = i * 2.399, r = 2 + Math.sqrt(i) * 0.55; inst[i * 4] = Math.cos(a) * r; inst[i * 4 + 1] = (i % 7) * 0.5 - 1.5; inst[i * 4 + 2] = Math.sin(a) * r - 18; inst[i * 4 + 3] = 0.5 + (i % 5) * 0.12; }
    const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
    let b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, S.pos, gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, inst, gl.STATIC_DRAW); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 0, 0); gl.vertexAttribDivisor(1, 1);
    b = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, S.idx, gl.STATIC_DRAW);
    const f = 1 / Math.tan(0.6), asp = 1920 / 1080, n = 0.1, fa = 200;
    const VP = new Float32Array([f / asp, 0, 0, 0, 0, f, 0, 0, 0, 0, (fa + n) / (n - fa), -1, 0, 0, 2 * fa * n / (n - fa), 0]);
    gl.useProgram(p); gl.uniformMatrix4fv(gl.getUniformLocation(p, "VP"), false, VP); const tl = gl.getUniformLocation(p, "T");
    gl.enable(gl.DEPTH_TEST); const px = new Uint8Array(4); const ft = [], all = []; const t0 = performance.now(); let warm = 20;
    while (performance.now() - t0 < seconds * 1000) {
      const a = performance.now(); gl.uniform1f(tl, (a - t0) / 1000); gl.clearColor(0.05, 0.06, 0.1, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.drawElementsInstanced(gl.TRIANGLES, S.idx.length, gl.UNSIGNED_INT, 0, COUNT); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      const d = performance.now() - a; all.push(d); if (warm-- <= 0) ft.push(d); report((performance.now() - t0) / (seconds * 1000), d); await yieldNow();
    }
    gl.disable(gl.DEPTH_TEST);
    return Object.assign(stats(ft.length >= 3 ? ft : all), { triangles: S.idx.length / 3 * COUNT, resolution: "1920x1080" });
  }

  async function fxScene(gl, canvas, seconds, report) {
    const W = 3840, H = 2160; canvas.width = 640; canvas.height = 360;
    const quadVS = `#version 300 es
      const vec2 v[3]=vec2[3](vec2(-1,-1),vec2(3,-1),vec2(-1,3)); out vec2 uv; void main(){ uv=v[gl_VertexID]*0.5+0.5; gl_Position=vec4(v[gl_VertexID],0,1);} `;
    const blur = prog(gl, quadVS, `#version 300 es
      precision highp float; uniform sampler2D tex; uniform vec2 dir; in vec2 uv; out vec4 o;
      void main(){ vec4 c=vec4(0.0); float wsum=0.0; for(int i=-16;i<=16;i++){ float w=exp(-float(i*i)/90.0); c+=texture(tex,uv+dir*float(i))*w; wsum+=w;} o=c/wsum; }`);
    const grade = prog(gl, quadVS, `#version 300 es
      precision highp float; uniform sampler2D tex; uniform sampler2D tex2; in vec2 uv; out vec4 o;
      void main(){ vec4 a=texture(tex,uv), b=texture(tex2,uv); vec3 c=mix(a.rgb,b.rgb,0.5); c=pow(c,vec3(0.9)); c=(c-0.5)*1.15+0.5; float l=dot(c,vec3(0.299,0.587,0.114)); c=mix(vec3(l),c,1.2); o=vec4(c,1.0);} `);
    const mk = () => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, W, H, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE); const f = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); return { t, f }; };
    const A = mk(), B = mk(), C = mk();
    // исходный «кадр видео» 3840×2160: процедурная картинка (цветные волны + мелкая сетка + шум), чтобы размытие и цвет были видны
    const gen = prog(gl, quadVS, `#version 300 es
      precision highp float; in vec2 uv; out vec4 o;
      float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
      void main(){ vec2 p=uv*vec2(16.0,9.0); float w=sin(p.x*1.7+sin(p.y*2.3))*0.5+0.5; vec3 c=0.5+0.5*cos(6.2831*(vec3(0.0,0.33,0.67)+w+uv.x*0.6));
        float grid=step(0.92,fract(uv.x*96.0))+step(0.92,fract(uv.y*54.0)); c=mix(c,vec3(1.0),clamp(grid,0.0,1.0)*0.6);
        c+= (h(floor(uv*vec2(3840.0,2160.0)))-0.5)*0.25; o=vec4(clamp(c,0.0,1.0),1.0); }`);
    gl.bindFramebuffer(gl.FRAMEBUFFER, A.f); gl.viewport(0, 0, W, H); gl.useProgram(gen); gl.drawArrays(gl.TRIANGLES, 0, 3);
    const px = new Uint8Array(4); const ft = [], all = []; const t0 = performance.now(); let warm = 3;
    const pass = (p, src, dst, dx, dy, src2) => { gl.bindFramebuffer(gl.FRAMEBUFFER, dst ? dst.f : null); gl.viewport(0, 0, dst ? W : 640, dst ? H : 360); gl.useProgram(p); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, src.t); gl.uniform1i(gl.getUniformLocation(p, "tex"), 0);
      if (src2) { gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, src2.t); gl.uniform1i(gl.getUniformLocation(p, "tex2"), 1); }
      if (dx !== undefined) gl.uniform2f(gl.getUniformLocation(p, "dir"), dx, dy); gl.drawArrays(gl.TRIANGLES, 0, 3); };
    while (performance.now() - t0 < seconds * 1000) {
      const a = performance.now();
      pass(blur, A, B, 2 / W, 0); pass(blur, B, C, 0, 2 / H); pass(blur, C, B, 3 / W, 0); pass(blur, B, C, 0, 3 / H); pass(grade, C, null, undefined, undefined, A);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      const d = performance.now() - a; all.push(d); if (warm-- <= 0) ft.push(d); report((performance.now() - t0) / (seconds * 1000), d); await yieldNow();
    }
    return Object.assign(stats(ft.length >= 3 ? ft : all), { resolution: "3840x2160", passes: 5 });
  }

  window.GpuBench = async function (opts) {
    opts = opts || {}; const canvas = document.getElementById("gpuCanvas"); const prog_ = opts.onProgress || (() => { });
    const gl = canvas.getContext("webgl2", { antialias: false, powerPreference: "high-performance", failIfMajorPerformanceCaveat: false, preserveDrawingBuffer: true });
    if (!gl) throw new Error("WebGL2 недоступен в этом браузере");
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    const renderer = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    const vendor = ext ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR);
    const software = /swiftshader|llvmpipe|software|basic render|softpipe/i.test(renderer);
    let hidden = false; const vis = () => { if (document.hidden) hidden = true; }; document.addEventListener("visibilitychange", vis);
    const secs = software ? 4 : (opts.seconds || 12);
    const out = { renderer, vendor, software, userAgent: navigator.userAgent.slice(0, 160) };
    try {
      const hud = opts.onFrame || (() => { }); let acc = [], tl = performance.now();
      const only = opts.only || ["game", "fx"], both = only.length > 1;
      const mk = (scene, off, k) => (p, d) => { prog_(off + p * k, scene); if (d != null) acc.push(d); const now = performance.now(); if (now - tl > 500 && acc.length) { const avg = acc.reduce((a, b) => a + b, 0) / acc.length; hud({ scene, fps: 1000 / avg, ms: avg, frames: acc.length }); acc = []; tl = now; } };
      if (only.includes("game")) out.game = await gameScene(gl, canvas, secs, mk("Игровая сцена 1080p (800 тыс. треугольников, освещение)", 0, both ? 0.5 : 1));
      if (only.includes("fx")) out.fx = await fxScene(gl, canvas, secs, mk("Эффекты монтажа 4K (blur ×4 + цветокоррекция), показан предпросмотр", both ? 0.5 : 0, both ? 0.5 : 1));
    } finally { document.removeEventListener("visibilitychange", vis); }
    out.hiddenDuring = hidden;
    return out;
  };
})();

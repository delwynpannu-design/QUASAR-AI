/* QUASAR AI — 3D revolving reactor core */
(function () {
    const canvas = document.getElementById('core-canvas');
    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.1, 100);
    camera.position.set(0, 1.6, 6.5);

    const group = new THREE.Group();
    scene.add(group);

    // central plasma core
    const coreGeo = new THREE.SphereGeometry(1.35, 64, 64);
    const coreMat = new THREE.MeshBasicMaterial({ color: 0x00e8ff, transparent: true, opacity: 0.85 });
    const core = new THREE.Mesh(coreGeo, coreMat);
    group.add(core);

    const coreHalo = new THREE.Mesh(
        new THREE.SphereGeometry(1.5, 48, 48),
        new THREE.MeshBasicMaterial({ color: 0x00a7d6, transparent: true, opacity: 0.18, wireframe: true })
    );
    group.add(coreHalo);

    // electric inner field
    const innerLines = new THREE.Mesh(
        new THREE.SphereGeometry(1.05, 24, 24),
        new THREE.MeshBasicMaterial({ color: 0xbffcff, transparent: true, opacity: 0.35, wireframe: true })
    );
    group.add(innerLines);

    // glow sprite
    const glowTex = makeGlowTexture();
    const glow = new THREE.Sprite(new THREE.SpriteMaterial({
        map: glowTex, color: 0x00e8ff, transparent: true, opacity: 0.65,
        blending: THREE.AdditiveBlending
    }));
    glow.scale.set(7, 7, 1);
    group.add(glow);

    // core light
    const light = new THREE.PointLight(0x00e8ff, 2.2, 20);
    group.add(light);
    scene.add(new THREE.AmbientLight(0x223355, 0.8));

    // revolving rings
    function ring(radius, tube, color, tiltX, tiltY, opacity) {
        const m = new THREE.Mesh(
            new THREE.TorusGeometry(radius, tube, 16, 120),
            new THREE.MeshBasicMaterial({ color, transparent: true, opacity, blending: THREE.AdditiveBlending })
        );
        m.rotation.x = tiltX; m.rotation.y = tiltY;
        group.add(m);
        return m;
    }
    const ringA = ring(2.15, 0.045, 0x00f0ff, 1.15, 0.4, 0.85);
    const ringB = ring(2.75, 0.05, 0xff3df0, 0.4, -0.9, 0.75);
    const ringC = ring(3.35, 0.035, 0x7aa7ff, -1.3, 0.7, 0.7);

    // orbiting particle swarm (lightweight on memory)
    const N = 420;
    const pos = new Float32Array(N * 3);
    for (let i = 0; i < N; i++) {
        const r = 1.8 + Math.random() * 2.4;
        const th = Math.random() * Math.PI * 2;
        const ph = Math.acos(2 * Math.random() - 1);
        pos[i * 3] = r * Math.sin(ph) * Math.cos(th);
        pos[i * 3 + 1] = r * Math.sin(ph) * Math.sin(th) * 0.6;
        pos[i * 3 + 2] = r * Math.cos(ph);
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const particles = new THREE.Points(pGeo, new THREE.PointsMaterial({
        color: 0x66f6ff, size: 0.035, transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending
    }));
    group.add(particles);

    // deep starfield
    const starGeo = new THREE.BufferGeometry();
    const sN = 1400;
    const sPos = new Float32Array(sN * 3);
    for (let i = 0; i < sN; i++) {
        sPos[i * 3] = (Math.random() - 0.5) * 120;
        sPos[i * 3 + 1] = (Math.random() - 0.5) * 90;
        sPos[i * 3 + 2] = (Math.random() - 0.5) * 120;
    }
    starGeo.setAttribute('position', new THREE.BufferAttribute(sPos, 3));
    const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({
        color: 0x9fc4ff, size: 0.09, transparent: true, opacity: 0.8
    }));
    scene.add(stars);

    // mouse parallax
    let mx = 0, my = 0, tx = 0, ty = 0;
    window.addEventListener('mousemove', e => {
        mx = (e.clientX / window.innerWidth - 0.5) * 2;
        my = (e.clientY / window.innerHeight - 0.5) * 2;
    });

    // pause heavy rendering when the tab is hidden to save battery/CPU
    let runningAnim = true;
    document.addEventListener('visibilitychange', () => {
        runningAnim = !document.hidden;
        if (runningAnim) animate();
    });
    let t = 0;
    let wakeBoost = 0;
    function makeGlowTexture() {
        const c = document.createElement('canvas'); c.width = c.height = 256;
        const g = c.getContext('2d');
        const grd = g.createRadialGradient(128, 128, 0, 128, 128, 128);
        grd.addColorStop(0, 'rgba(190,255,255,1)');
        grd.addColorStop(0.4, 'rgba(0,232,255,0.55)');
        grd.addColorStop(1, 'rgba(0,232,255,0)');
        g.fillStyle = grd; g.fillRect(0, 0, 256, 256);
        const tex = new THREE.CanvasTexture(c);
        return tex;
    }

    function animate() {
        if (!runningAnim) return;
        requestAnimationFrame(animate);
        t += 0.016;
        tx += (mx - tx) * 0.04;
        ty += (my - ty) * 0.04;
        camera.position.x = Math.sin(tx) * 1.4;
        camera.position.y = 1.6 + Math.sin(ty) * 1.0;
        camera.lookAt(0, 0, 0);

        const pulse = 1 + Math.sin(t * 2.2) * 0.05 + Math.sin(t * 5.7) * 0.02;
        if (wakeBoost > 0) wakeBoost = Math.max(0, wakeBoost - 0.05);
        core.scale.set(pulse + wakeBoost * 0.6, pulse + wakeBoost * 0.6, pulse + wakeBoost * 0.6);
        glow.material.opacity = 0.55 + Math.sin(t * 2.2) * 0.15 + wakeBoost * 0.3;

        ringA.rotation.z += 0.016; ringA.rotation.x += 0.003;
        ringB.rotation.z -= 0.013; ringB.rotation.y += 0.004;
        ringC.rotation.z += 0.009; ringC.rotation.x -= 0.002;
        group.rotation.y += 0.0018;
        group.rotation.x = Math.sin(t * 0.5) * 0.06;
        particles.rotation.y += 0.004;
        particles.rotation.x += 0.001;
        stars.rotation.y += 0.0002;
        innerLines.rotation.y -= 0.02;
        innerLines.rotation.x += 0.008;
        coreHalo.rotation.y += 0.006;
        renderer.render(scene, camera);
    }
    animate();

    window.addEventListener('resize', () => {
        camera.aspect = window.innerWidth / window.innerHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(window.innerWidth, window.innerHeight);
    });

    window.QUASARCORE = {
        group, core,
        wake: function () {
            // visual surge when the wake word is heard
            wakeBoost = 1;
            core.material.color.setHex(0xffd700);
            setTimeout(() => { core.material.color.setHex(0x00e8ff); }, 900);
        }
    };
})();
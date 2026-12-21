/**
 * ═════════════════════════════════════════════════════════════════════════════
 *  J.A.R.V.I.S 3D HOLOGRAPHIC ARC REACTOR (سمير — النواة ثلاثية الأبعاد)
 *  Three.js WebGL Interactive Reactor with Audio Reactivity & Mouse Parallax
 * ═════════════════════════════════════════════════════════════════════════════
 */

(function () {
  'use strict';

  let scene, camera, renderer, container, canvas;
  let reactorGroup, corePoints, coreGeometry, innerCoreMesh, outerRings = [], ambientParticles;
  let currentState = 'idle';
  let mouseX = 0, mouseY = 0, targetRotX = 0, targetRotY = 0;
  let clock = new THREE.Clock();
  let baseRadius = 60;
  let stateColors = {
    idle: { primary: new THREE.Color(0xff3857), secondary: new THREE.Color(0x8e102a), accent: new THREE.Color(0xffa45c) },
    listening: { primary: new THREE.Color(0xffc04a), secondary: new THREE.Color(0xff7138), accent: new THREE.Color(0xff3c5a) },
    thinking: { primary: new THREE.Color(0xff642e), secondary: new THREE.Color(0xc51c42), accent: new THREE.Color(0xffc04a) },
    speaking: { primary: new THREE.Color(0xfff1df), secondary: new THREE.Color(0xff3857), accent: new THREE.Color(0xffa347) }
  };
  let targetPrimaryColor = stateColors.idle.primary.clone();
  let currentPrimaryColor = stateColors.idle.primary.clone();
  let pulseIntensity = 0;

  function init() {
    container = document.getElementById('jarvis-orb');
    canvas = document.getElementById('jarvis-3d-canvas');
    if (!container || !canvas) {
      setTimeout(init, 100);
      return;
    }
    if (typeof THREE === 'undefined') {
      container.classList.add('orb-fallback');
      console.warn('[Samir Orb] Three.js did not load; using CSS fallback.');
      return;
    }

    const rect = container.getBoundingClientRect();
    const width = Math.max(rect.width || 340, 280);
    const height = Math.max(rect.height || 340, 280);

    // Scene setup
    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 1000);
    camera.position.z = 210;

    try {
      renderer = new THREE.WebGLRenderer({
        canvas: canvas,
        alpha: true,
        antialias: true,
        powerPreference: 'high-performance'
      });
    } catch (error) {
      // Keep a graceful CSS orb for browsers or devices without WebGL support.
      container.classList.add('orb-fallback');
      console.warn('[Samir Orb] WebGL unavailable; using CSS fallback.', error);
      return;
    }
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

    reactorGroup = new THREE.Group();
    scene.add(reactorGroup);

    // Lights
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.6);
    scene.add(ambientLight);

    const pointLight = new THREE.PointLight(0xff3857, 2.5, 300);
    pointLight.position.set(0, 0, 50);
    reactorGroup.add(pointLight);

    // 1. Central Core Point Cloud (Quantum Particle Sphere)
    buildParticleCore();

    // 2. Inner Polyhedral Arc Crystal (Icosahedron Wireframe)
    buildInnerCore();

    // 3. Gyroscopic Holographic Rings
    buildHolographicRings();

    // 4. Ambient Floating Dust Nebula
    buildAmbientParticles();

    // Event listeners
    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('resize', onWindowResize);

    // Observer for state changes on #jarvis-orb element (idle, listening, thinking, speaking)
    observeOrbState();

    // Start loop
    animate();
  }

  function createGlowTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 64;
    canvas.height = 64;
    const ctx = canvas.getContext('2d');
    const grad = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0, 'rgba(255, 255, 255, 1)');
    grad.addColorStop(0.2, 'rgba(255, 211, 186, 0.96)');
    grad.addColorStop(0.52, 'rgba(255, 48, 81, 0.72)');
    grad.addColorStop(0.78, 'rgba(160, 12, 45, 0.24)');
    grad.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(canvas);
  }

  function buildParticleCore() {
    const particleCount = 3400;
    coreGeometry = new THREE.BufferGeometry();
    const positions = new Float32Array(particleCount * 3);
    const originalPositions = new Float32Array(particleCount * 3);
    const scales = new Float32Array(particleCount);

    for (let i = 0; i < particleCount; i++) {
      const u = Math.random();
      const v = Math.random();
      const theta = u * 2.0 * Math.PI;
      const phi = Math.acos(2.0 * v - 1.0);
      // Volumetric, soft-edged dust shell rather than a rigid geometric sphere.
      const r = baseRadius * 0.78 * (0.68 + Math.random() * 0.54);

      const x = r * Math.sin(phi) * Math.cos(theta);
      const y = r * Math.sin(phi) * Math.sin(theta);
      const z = r * Math.cos(phi);

      positions[i * 3] = x;
      positions[i * 3 + 1] = y;
      positions[i * 3 + 2] = z;

      originalPositions[i * 3] = x;
      originalPositions[i * 3 + 1] = y;
      originalPositions[i * 3 + 2] = z;

      scales[i] = Math.random() * 2.2 + 0.8;
    }

    coreGeometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    coreGeometry.userData = { originalPositions, scales };

    const material = new THREE.PointsMaterial({
      size: 2.5,
      map: createGlowTexture(),
      color: stateColors.idle.primary,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false
    });

    corePoints = new THREE.Points(coreGeometry, material);
    reactorGroup.add(corePoints);
  }

  function buildInnerCore() {
    const geom = new THREE.IcosahedronGeometry(baseRadius * 0.35, 1);
    const wireGeom = new THREE.WireframeGeometry(geom);
    const mat = new THREE.LineBasicMaterial({
      color: 0xff5062,
      transparent: true,
      opacity: 0.75,
      blending: THREE.AdditiveBlending
    });
    innerCoreMesh = new THREE.LineSegments(wireGeom, mat);
    reactorGroup.add(innerCoreMesh);

    // Inner pulsing solid nucleus
    const nucGeom = new THREE.SphereGeometry(baseRadius * 0.16, 16, 16);
    const nucMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.9,
      blending: THREE.AdditiveBlending
    });
    const nucleus = new THREE.Mesh(nucGeom, nucMat);
    innerCoreMesh.add(nucleus);
  }

  function buildHolographicRings() {
    outerRings = [];

    // Ring 1: Inner Gyroscope (Tilted Ring with segment markers)
    const r1Geom = new THREE.TorusGeometry(baseRadius * 0.92, 0.7, 12, 90);
    const r1Mat = new THREE.MeshBasicMaterial({
      color: 0xff3857,
      wireframe: true,
      transparent: true,
      opacity: 0.32,
      blending: THREE.AdditiveBlending
    });
    const ring1 = new THREE.Mesh(r1Geom, r1Mat);
    ring1.rotation.x = Math.PI / 3;
    ring1.userData = { speedX: 0.4, speedY: 0.6, speedZ: 0.2 };
    reactorGroup.add(ring1);
    outerRings.push(ring1);

    // Ring 2: Equatorial Tech Ring with segmented dashes
    const r2Geom = new THREE.RingGeometry(baseRadius * 1.15, baseRadius * 1.22, 64);
    const r2Mat = new THREE.MeshBasicMaterial({
      color: 0xffa34a,
      side: THREE.DoubleSide,
      wireframe: true,
      transparent: true,
      opacity: 0.24,
      blending: THREE.AdditiveBlending
    });
    const ring2 = new THREE.Mesh(r2Geom, r2Mat);
    ring2.rotation.y = Math.PI / 4;
    ring2.userData = { speedX: -0.3, speedY: 0.25, speedZ: 0.5 };
    reactorGroup.add(ring2);
    outerRings.push(ring2);

    // Ring 3: Outer Orbital Gold/Cyan Shield Ring
    const r3Geom = new THREE.TorusGeometry(baseRadius * 1.38, 0.9, 16, 100);
    const r3Mat = new THREE.MeshBasicMaterial({
      color: 0xffb703,
      transparent: true,
      opacity: 0.6,
      blending: THREE.AdditiveBlending
    });
    const ring3 = new THREE.Mesh(r3Geom, r3Mat);
    ring3.rotation.z = -Math.PI / 5;
    ring3.userData = { speedX: 0.2, speedY: -0.4, speedZ: -0.3 };
    reactorGroup.add(ring3);
    outerRings.push(ring3);

    // Ring 4: Outer HUD Tech Perimeter
    const r4Geom = new THREE.RingGeometry(baseRadius * 1.55, baseRadius * 1.57, 48);
    const r4Mat = new THREE.MeshBasicMaterial({
      color: 0xff526a,
      side: THREE.DoubleSide,
      wireframe: true,
      transparent: true,
      opacity: 0.12,
      blending: THREE.AdditiveBlending
    });
    const ring4 = new THREE.Mesh(r4Geom, r4Mat);
    ring4.userData = { speedX: -0.15, speedY: -0.15, speedZ: 0.2 };
    reactorGroup.add(ring4);
    outerRings.push(ring4);
  }

  function buildAmbientParticles() {
    const count = 350;
    const geom = new THREE.BufferGeometry();
    const pos = new Float32Array(count * 3);

    for (let i = 0; i < count; i++) {
      pos[i * 3] = (Math.random() - 0.5) * 320;
      pos[i * 3 + 1] = (Math.random() - 0.5) * 320;
      pos[i * 3 + 2] = (Math.random() - 0.5) * 200;
    }
    geom.setAttribute('position', new THREE.BufferAttribute(pos, 3));

    const mat = new THREE.PointsMaterial({
      size: 1.8,
      color: 0xff5365,
      transparent: true,
      opacity: 0.42,
      blending: THREE.AdditiveBlending,
      depthWrite: false
    });

    ambientParticles = new THREE.Points(geom, mat);
    scene.add(ambientParticles);
  }

  function onMouseMove(event) {
    const x = (event.clientX / window.innerWidth) * 2 - 1;
    const y = -(event.clientY / window.innerHeight) * 2 + 1;
    targetRotY = x * 0.45;
    targetRotX = -y * 0.35;
  }

  function onWindowResize() {
    if (!container || !renderer || !camera) return;
    const rect = container.getBoundingClientRect();
    const width = Math.max(rect.width || 340, 280);
    const height = Math.max(rect.height || 340, 280);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height);
  }

  function observeOrbState() {
    if (!container) return;
    const observer = new MutationObserver(() => {
      if (container.classList.contains('speaking')) {
        setReactorState('speaking');
      } else if (container.classList.contains('listening')) {
        setReactorState('listening');
      } else if (container.classList.contains('thinking')) {
        setReactorState('thinking');
      } else {
        setReactorState('idle');
      }
    });
    observer.observe(container, { attributes: true, attributeFilter: ['class'] });
  }

  function setReactorState(state) {
    if (currentState === state) return;
    currentState = state;
    if (stateColors[state]) {
      targetPrimaryColor.copy(stateColors[state].primary);
    }
  }

  // Allow external scripts to trigger pulse / audio react
  window.updateJarvis3DState = function (state) {
    setReactorState(state);
  };

  window.pulseJarvis3D = function (intensity) {
    pulseIntensity = Math.min(Math.max(intensity, 0), 1.0);
  };

  function animate() {
    requestAnimationFrame(animate);

    const delta = clock.getDelta();
    const elapsed = clock.getElapsedTime();

    // Lerp colors
    currentPrimaryColor.lerp(targetPrimaryColor, delta * 3.5);
    if (corePoints && corePoints.material) {
      corePoints.material.color.copy(currentPrimaryColor);
    }
    if (innerCoreMesh && innerCoreMesh.material) {
      innerCoreMesh.material.color.copy(currentPrimaryColor);
    }

    // Interactive mouse rotation tracking (Parallax)
    reactorGroup.rotation.y += (targetRotY - reactorGroup.rotation.y) * 0.05;
    reactorGroup.rotation.x += (targetRotX - reactorGroup.rotation.x) * 0.05;

    // Decay pulse intensity
    pulseIntensity *= 0.92;

    // Dynamic state modifiers
    let speedMult = 1.0;
    let particleDisplace = 0;
    let baseScale = 1.0;

    if (currentState === 'speaking') {
      speedMult = 2.4;
      baseScale = 1.08 + Math.sin(elapsed * 14) * 0.08 + pulseIntensity * 0.25;
      particleDisplace = Math.sin(elapsed * 20) * 4.5;
    } else if (currentState === 'listening') {
      speedMult = 1.7;
      baseScale = 1.05 + Math.sin(elapsed * 8) * 0.04;
      particleDisplace = Math.sin(elapsed * 12) * 2.5;
    } else if (currentState === 'thinking') {
      speedMult = 3.2;
      baseScale = 0.96 + Math.sin(elapsed * 10) * 0.06;
      particleDisplace = Math.cos(elapsed * 16) * 3.5;
    } else {
      // Idle: smooth relaxing breathing
      speedMult = 0.85;
      baseScale = 1.0 + Math.sin(elapsed * 1.5) * 0.03;
      particleDisplace = Math.sin(elapsed * 2.5) * 1.2;
    }

    // Apply scaling
    reactorGroup.scale.set(baseScale, baseScale, baseScale);

    // Rotate core
    if (corePoints) {
      corePoints.rotation.y += delta * 0.3 * speedMult;
      corePoints.rotation.x += delta * 0.15 * speedMult;

      // Animate individual core particles for organic quantum feel
      const positions = coreGeometry.attributes.position.array;
      const originals = coreGeometry.userData.originalPositions;
      const scales = coreGeometry.userData.scales;
      const count = originals.length / 3;

      for (let i = 0; i < count; i++) {
        const idx = i * 3;
        const wave = Math.sin(elapsed * 3.0 + i) * (particleDisplace * 0.6);
        positions[idx] = originals[idx] + (originals[idx] / baseRadius) * wave;
        positions[idx + 1] = originals[idx + 1] + (originals[idx + 1] / baseRadius) * wave;
        positions[idx + 2] = originals[idx + 2] + (originals[idx + 2] / baseRadius) * wave;
      }
      coreGeometry.attributes.position.needsUpdate = true;
    }

    // Rotate inner crystal core
    if (innerCoreMesh) {
      innerCoreMesh.rotation.y -= delta * 0.7 * speedMult;
      innerCoreMesh.rotation.z += delta * 0.5 * speedMult;
    }

    // Rotate gyroscopic rings
    outerRings.forEach((ring, idx) => {
      const sp = ring.userData;
      ring.rotation.x += delta * sp.speedX * speedMult;
      ring.rotation.y += delta * sp.speedY * speedMult;
      ring.rotation.z += delta * sp.speedZ * speedMult;
    });

    // Rotate ambient nebula particles
    if (ambientParticles) {
      ambientParticles.rotation.y += delta * 0.04;
      ambientParticles.rotation.x -= delta * 0.02;
    }

    renderer.render(scene, camera);
  }

  // Initialize on DOM load
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();


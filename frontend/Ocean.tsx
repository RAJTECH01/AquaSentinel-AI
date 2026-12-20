import React, { useRef, useEffect } from "react";
import * as T from "three";
export default function Ocean({ playing }: { playing: boolean }) {
  const setMotion = useRef<((play: boolean) => void) | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current!;
    let r: T.WebGLRenderer;
    try {
      const canvas = document.createElement("canvas");
      const context = canvas.getContext("webgl2", {
        alpha: true,
        antialias: true,
      });
      if (!context) return;
      r = new T.WebGLRenderer({
        canvas,
        context,
        alpha: true,
        antialias: true,
      });
    } catch {
      return;
    }
    el.append(r.domElement);
    const scene = new T.Scene(),
      camera = new T.PerspectiveCamera(40, 1, 0.1, 60);
    camera.position.set(0, 1.2, 8);
    camera.lookAt(0, 0, 0);
    const g = new T.SphereGeometry(1, 80, 64),
      p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      let y = p.getY(i),
        k = 1 - 0.48 * y;
      p.setXYZ(i, p.getX(i) * k, 1.55 * y + 0.65 * y * y, p.getZ(i) * k);
    }
    g.computeVertexNormals();
    const drop = new T.Mesh(
      g,
      new T.ShaderMaterial({
        vertexShader: `varying vec3 n,v;void main(){n=normalMatrix*normal;vec4 q=modelViewMatrix*vec4(position,1.);v=-q.xyz;gl_Position=projectionMatrix*q;}`,
        fragmentShader: `varying vec3 n,v;void main(){vec3 N=normalize(n),R=reflect(-normalize(v),N);float f=pow(1.-max(dot(N,normalize(v)),0.),2.);float a=smoothstep(.73,1.,abs(R.y+.13*sin(4.*R.x)));vec3 c=mix(vec3(.0,.12,.24),vec3(0.,.83,.91),a*.75+f);c+=vec3(.86,1.,1.)*(pow(max(dot(R,normalize(vec3(-.7,.6,.35))),0.),46.)+f*.8);gl_FragColor=vec4(c,1.);}`,
      }),
    );
    scene.add(drop);
    const plane = new T.PlaneGeometry(36, 20, 180, 100);
    plane.rotateX(-Math.PI / 2);
    const sea = new T.Mesh(
      plane,
      new T.MeshPhongMaterial({
        color: 0x00668a,
        specular: 0x91faff,
        shininess: 48,
        side: T.DoubleSide,
      }),
    );
    sea.position.y = -1.42;
    scene.add(sea, new T.HemisphereLight(0x00d4e8, 0x003b5c, 1.8));
    const sun = new T.DirectionalLight(0xeaffff, 3);
    sun.position.set(3, 2, -6);
    scene.add(sun);
    let mx = 0;
    function move(e: PointerEvent) {
      mx = e.clientX / innerWidth - 0.5;
    }
    let running = false;
    function size() {
      camera.aspect = el.clientWidth / el.clientHeight;
      camera.updateProjectionMatrix();
      r.setPixelRatio(Math.min(devicePixelRatio, 1.5));
      r.setSize(el.clientWidth, el.clientHeight);
      drop.position.x = camera.aspect > 1 ? camera.aspect * 1.31 : 0;
      drop.scale.setScalar(camera.aspect > 1 ? 1 : 0.67);
    }
    function resize() {
      size();
      if (!r.getContext().isContextLost()) r.render(scene, camera);
    }
    size();
    window.addEventListener("resize", resize);
    window.addEventListener("pointermove", move);
    function draw(ms: number) {
      if (el.getBoundingClientRect().bottom < 0) return;
      const t = ms * 0.001;
      drop.position.y = 0.12 * Math.sin(t * 1.6);
      drop.rotation.z = 0.13 * mx;
      let a = plane.attributes.position;
      for (let i = 0; i < a.count; i++) {
        let x = a.getX(i),
          z = a.getZ(i),
          d = Math.hypot(x - drop.position.x, z);
        a.setY(
          i,
          0.11 * Math.sin(2 * x + z + t) +
            0.07 * Math.cos(3 * z - 1.3 * t + x) +
            (0.13 * Math.sin(9 * d - 2 * t)) / (1 + d),
        );
      }
      a.needsUpdate = true;
      plane.computeVertexNormals();
      r.render(scene, camera);
    }
    const canvas = r.domElement;
    function lost() {
      r.setAnimationLoop(null);
      el.classList.remove("webglReady");
    }
    function restore() {
      if (r.getContext().isContextLost()) return;
      draw(0);
      el.classList.add("webglReady");
      if (running) r.setAnimationLoop(draw);
    }
    canvas.addEventListener("webglcontextlost", lost);
    canvas.addEventListener("webglcontextrestored", restore);
    restore();
    setMotion.current = (play) => {
      running = play;
      r.setAnimationLoop(play && !r.getContext().isContextLost() ? draw : null);
    };
    return () => {
      r.setAnimationLoop(null);
      setMotion.current = null;
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("webglcontextrestored", restore);
      el.classList.remove("webglReady");
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", move);
      g.dispose();
      plane.dispose();
      sea.material.dispose();
      drop.material.dispose();
      r.dispose();
      r.domElement.remove();
    };
  }, []);
  useEffect(() => {
    setMotion.current?.(playing);
  }, [playing]);
  return <div className="ocean" aria-hidden="true" ref={ref} />;
}

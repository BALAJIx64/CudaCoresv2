import { useEffect, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

export type CameraCommand =
  | { type: "perspective"; nonce: number }
  | { type: "top_down"; nonce: number }
  | { type: "reset"; nonce: number }
  | { type: "focus_point"; target: [number, number, number]; nonce: number };

interface CameraRigProps {
  command: CameraCommand | null;
  followTarget: [number, number, number] | null;
}

const _followVec = new THREE.Vector3();
const _forward = new THREE.Vector3();
const _right = new THREE.Vector3();
const _move = new THREE.Vector3();
const _up = new THREE.Vector3(0, 1, 0);

const PAN_KEYS = new Set(["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "ShiftLeft", "ShiftRight"]);

export function CameraRig({ command, followTarget }: CameraRigProps) {
  const { camera, gl } = useThree();
  const controlsRef = useRef<OrbitControls | null>(null);
  const pressedKeysRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    const isTypingTarget = (el: EventTarget | null): boolean => {
      if (!(el instanceof HTMLElement)) return false;
      const tag = el.tagName;
      return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
    };

    const onKeyDown = (e: KeyboardEvent) => {
      if (isTypingTarget(e.target)) return;
      if (PAN_KEYS.has(e.code) || PAN_KEYS.has(e.key)) {
        if (e.key.startsWith("Arrow")) e.preventDefault();
        pressedKeysRef.current.add(e.code || e.key);
      }
    };

    const onKeyUp = (e: KeyboardEvent) => {
      pressedKeysRef.current.delete(e.code);
      pressedKeysRef.current.delete(e.key);
    };

    const onBlur = () => {
      pressedKeysRef.current.clear();
    };

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    window.addEventListener("blur", onBlur);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      window.removeEventListener("blur", onBlur);
    };
  }, []);

  useEffect(() => {
    const controls = new OrbitControls(camera, gl.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    // Prevent camera from penetrating roads or buildings
    controls.maxPolarAngle = Math.PI * 0.42;
    controls.minPolarAngle = 0.08;
    controls.minDistance = 24;
    controls.maxDistance = 1450;
    controls.target.set(0, 4, 0);
    camera.position.set(0, 390, 480);
    controls.update();
    controlsRef.current = controls;
    (window as unknown as { __setCameraView?: (tx: number, ty: number, tz: number, cx: number, cy: number, cz: number) => void }).__setCameraView = (
      tx,
      ty,
      tz,
      cx,
      cy,
      cz
    ) => {
      controls.target.set(tx, ty, tz);
      camera.position.set(cx, cy, cz);
      controls.update();
    };
    return () => {
      delete (window as unknown as { __setCameraView?: unknown }).__setCameraView;
      controls.dispose();
    };
  }, [camera, gl]);

  useEffect(() => {
    const controls = controlsRef.current;
    if (!command || !controls) return;
    if (command.type === "reset" || command.type === "perspective") {
      controls.target.set(0, 4, 0);
      camera.position.set(0, 390, 480);
    } else if (command.type === "top_down") {
      controls.target.set(0, 0, 0);
      camera.position.set(0, 1180, 20);
    } else if (command.type === "focus_point") {
      const [tx, ty, tz] = command.target;
      controls.target.set(tx, ty, tz);
      camera.position.set(tx + 48, Math.max(42, ty + 48), tz + 58);
    }
    controls.update();
  }, [command, camera]);

  useFrame((_, delta) => {
    const controls = controlsRef.current;
    if (!controls) return;

    const keys = pressedKeysRef.current;
    const fwdInput = (keys.has("ArrowUp") ? 1 : 0) - (keys.has("ArrowDown") ? 1 : 0);
    const sideInput = (keys.has("ArrowRight") ? 1 : 0) - (keys.has("ArrowLeft") ? 1 : 0);

    if (fwdInput !== 0 || sideInput !== 0) {
      camera.getWorldDirection(_forward);
      _forward.y = 0;
      if (_forward.lengthSq() < 1e-6) {
        _forward.set(0, 0, -1);
      } else {
        _forward.normalize();
      }
      _right.crossVectors(_forward, _up).normalize();

      const dist = camera.position.distanceTo(controls.target);
      const boost = keys.has("ShiftLeft") || keys.has("ShiftRight") ? 2.2 : 1.0;
      const speed = Math.max(40, Math.min(480, dist * 0.85)) * boost;
      const dt = Math.min(delta, 0.05);

      _move.set(0, 0, 0);
      _move.addScaledVector(_forward, fwdInput);
      _move.addScaledVector(_right, sideInput);
      if (_move.lengthSq() > 1e-6) {
        _move.normalize().multiplyScalar(speed * dt);
        const nextTx = Math.max(-850, Math.min(850, controls.target.x + _move.x));
        const nextTz = Math.max(-850, Math.min(850, controls.target.z + _move.z));
        const dx = nextTx - controls.target.x;
        const dz = nextTz - controls.target.z;
        controls.target.x = nextTx;
        controls.target.z = nextTz;
        camera.position.x += dx;
        camera.position.z += dz;
      }
    } else if (followTarget) {
      _followVec.set(followTarget[0], followTarget[1], followTarget[2]);
      controls.target.lerp(_followVec, 0.12);
    }
    controls.update();
  });

  return null;
}

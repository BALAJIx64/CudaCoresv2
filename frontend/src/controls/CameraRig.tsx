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

export function CameraRig({ command, followTarget }: CameraRigProps) {
  const { camera, gl } = useThree();
  const controlsRef = useRef<OrbitControls | null>(null);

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

  useFrame(() => {
    const controls = controlsRef.current;
    if (!controls) return;
    if (followTarget) {
      _followVec.set(followTarget[0], followTarget[1], followTarget[2]);
      controls.target.lerp(_followVec, 0.12);
    }
    controls.update();
  });

  return null;
}

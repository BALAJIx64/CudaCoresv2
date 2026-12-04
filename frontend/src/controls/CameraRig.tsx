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

export function CameraRig({ command, followTarget }: CameraRigProps) {
  const { camera, gl } = useThree();
  const controlsRef = useRef<OrbitControls | null>(null);

  useEffect(() => {
    const controls = new OrbitControls(camera, gl.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.maxPolarAngle = Math.PI * 0.48;
    controls.minDistance = 25;
    controls.maxDistance = 1600;
    controls.target.set(0, 0, 0);
    camera.position.set(0, 420, 520);
    controls.update();
    controlsRef.current = controls;
    return () => {
      controls.dispose();
    };
  }, [camera, gl]);

  useEffect(() => {
    const controls = controlsRef.current;
    if (!command || !controls) return;
    if (command.type === "reset" || command.type === "perspective") {
      controls.target.set(0, 0, 0);
      camera.position.set(0, 420, 520);
    } else if (command.type === "top_down") {
      controls.target.set(0, 0, 0);
      camera.position.set(0, 980, 12);
    } else if (command.type === "focus_point") {
      const [tx, ty, tz] = command.target;
      controls.target.set(tx, ty, tz);
      camera.position.set(tx + 65, ty + 75, tz + 85);
    }
    controls.update();
  }, [command, camera]);

  useFrame(() => {
    const controls = controlsRef.current;
    if (!controls) return;
    if (followTarget) {
      controls.target.lerp(new THREE.Vector3(...followTarget), 0.12);
    }
    controls.update();
  });

  return null;
}

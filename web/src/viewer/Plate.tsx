import { Line, RoundedBox } from "@react-three/drei";
import { useEffect, useMemo, type ReactNode } from "react";
import { CustomBlending, OneFactor, OneMinusSrcAlphaFactor, Path, SrcAlphaFactor, Vector3 } from "three";
import { plateMap, springSheet } from "../printing/plate";

/** A soft rectangular footprint below the plate, with no hard edge at the end of the plane. */
function Footprint({ width, depth, y }: { width: number; depth: number; y: number }) {
  return <mesh position={[0, y, 0]} rotation={[-Math.PI / 2, 0, 0]} renderOrder={-1.5}>
    <planeGeometry args={[width * 1.5, depth * 1.5]} />
    <shaderMaterial depthWrite={false} blending={CustomBlending}
      blendSrc={SrcAlphaFactor} blendDst={OneMinusSrcAlphaFactor} blendSrcAlpha={OneFactor} blendDstAlpha={OneMinusSrcAlphaFactor}
      vertexShader="varying vec2 p; void main(){ p = (uv - .5) * 1.5; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }"
      fragmentShader={`varying vec2 p;
        void main() {
          vec2 q = abs(p) - .425;
          float d = length(max(q, 0.)) + min(max(q.x, q.y), 0.) - .06;
          float shade = .21 * (1. - smoothstep(-.10, .14, d)) + .12 * (1. - smoothstep(-.04, .04, d));
          gl_FragColor = vec4(.035, .032, .03, shade);
          #include <colorspace_fragment>
        }`} />
  </mesh>;
}

export function BuildPlate({ size, dark, children }: { size: readonly number[]; dark?: boolean; children?: (sheet: ReactNode, muted: ReactNode) => ReactNode }) {
  const width = size[0]!, depth = size[1]!;
  const thickness = Math.min(...size) / 56;
  const map = useMemo(() => plateMap(width, depth), [width, depth]);
  const sheet = useMemo(() => springSheet(width, thickness, depth), [width, thickness, depth]);
  useEffect(() => () => map.dispose(), [map]);
  useEffect(() => () => sheet.dispose(), [sheet]);
  // Share one sheet and grid texture. Keep the inactive surface opaque so that
  // the bed below it never shows through the grid at grazing angles.
  const mutedMap = useMemo(() => ({ grid: { value: map }, base: { value: dark ? 0.012 : 0.32 } }), [map, dark]);
  const plate = (muted: boolean) => (
    <group name="Build plate preview">
      <Footprint width={width} depth={depth} y={-thickness - 1} />
      <RoundedBox name="Heated bed" position={[0, -thickness * 0.6, 0]} args={[width, thickness * 0.8, depth]} radius={thickness * 0.26} smoothness={2}>
        <meshStandardMaterial color={muted && !dark ? "#858585" : "#26292d"} roughness={0.48} metalness={0.36} />
      </RoundedBox>
      <mesh name="Build plate" geometry={sheet}>
        <meshStandardMaterial attach="material-0" color={muted ? "#888888" : "#777c7e"} roughness={0.45} metalness={0.36} />
        {muted ? <shaderMaterial attach="material-1" uniforms={mutedMap}
          vertexShader="varying vec2 v; void main(){ v = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }"
          fragmentShader={`uniform sampler2D grid; uniform float base; varying vec2 v;
            void main() {
              float grey = base + .18 * texture2D(grid, v).g;
              gl_FragColor = vec4(vec3(grey), 1.);
              #include <colorspace_fragment>
            }`} /> : <meshBasicMaterial attach="material-1" map={map} toneMapped={false} />}
      </mesh>
    </group>
  );
  return children ? children(plate(false), plate(true)) : plate(false);
}

/** Mark the edge through a model that extends beyond the plate. */
export function PlateEdge({ size, colour }: { size: readonly number[]; colour: string }) {
  const [wide, deep] = [size[0]!, size[1]!];
  const edge = useMemo(() => {
    const [x, y, r] = [wide / 2, deep / 2, Math.min(8, wide / 10, deep / 10)];
    const path = new Path().moveTo(r - x, -y).lineTo(x - r, -y).quadraticCurveTo(x, -y, x, r - y).lineTo(x, y - r).quadraticCurveTo(x, y, x - r, y).lineTo(r - x, y).quadraticCurveTo(-x, y, -x, y - r).lineTo(-x, r - y).quadraticCurveTo(-x, -y, r - x, -y);
    return path.getPoints(6).map(({ x, y }) => new Vector3(x, -0.15, y));
  }, [wide, deep]);
  return <Line points={edge} color={colour} lineWidth={1.6} transparent opacity={0.7} depthTest={false} renderOrder={5} />;
}

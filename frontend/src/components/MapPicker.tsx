import { useState } from 'react';
import { LocateFixed, MapPin, Navigation } from 'lucide-react';
import { AREAS, MAP_BOUNDS } from '../data/catalog';
import { cn } from '../lib/utils';

const W = 600;
const H = 260;

export function pointFor(lat: number, lng: number) {
  const x = ((lng - MAP_BOUNDS.minLng) / (MAP_BOUNDS.maxLng - MAP_BOUNDS.minLng)) * W;
  const y = ((MAP_BOUNDS.maxLat - lat) / (MAP_BOUNDS.maxLat - MAP_BOUNDS.minLat)) * H;
  return { x: Math.max(12, Math.min(W - 12, x)), y: Math.max(12, Math.min(H - 12, y)) };
}

function nearestArea(lat: number, lng: number) {
  let best = AREAS[0];
  let bestD = Infinity;
  AREAS.forEach((a) => {
    const dLat = (a.lat - lat) * 111;
    const dLng = (a.lng - lng) * 111 * Math.cos((lat * Math.PI) / 180);
    const d = dLat * dLat + dLng * dLng;
    if (d < bestD) {
      bestD = d;
      best = a;
    }
  });
  return best;
}

const LABEL_OFFSETS: Record<string, { dx: number; dy: number; anchor: 'start' | 'middle' | 'end' }> = {
  'Lodhi Colony': { dx: 0, dy: 26, anchor: 'middle' },
  'Jor Bagh': { dx: -4, dy: 24, anchor: 'middle' },
  'Khan Market': { dx: 0, dy: -13, anchor: 'middle' },
  'Sundar Nagar': { dx: 6, dy: -12, anchor: 'start' },
  'Golf Links': { dx: 6, dy: 19, anchor: 'start' },
  'Nizamuddin West': { dx: 4, dy: 24, anchor: 'end' },
  'Defence Colony': { dx: 0, dy: 22, anchor: 'middle' },
  'Lajpat Nagar': { dx: 0, dy: 24, anchor: 'middle' },
};

export interface MapMarker {
  lat: number;
  lng: number;
  tone?: 'emerald' | 'coral' | 'gold' | 'violet';
}

export function AreaMap({
  lat,
  lng,
  approximate = false,
  interactive = false,
  onPick,
  className,
  showLabels = true,
  markers = [],
}: {
  lat: number;
  lng: number;
  approximate?: boolean;
  interactive?: boolean;
  onPick?: (lat: number, lng: number, area: string) => void;
  className?: string;
  showLabels?: boolean;
  markers?: MapMarker[];
}) {
  const pin = pointFor(lat, lng);

  const handleClick = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!interactive || !onPick) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const fx = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    const fy = Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height));
    const nextLat = MAP_BOUNDS.maxLat - fy * (MAP_BOUNDS.maxLat - MAP_BOUNDS.minLat);
    const nextLng = MAP_BOUNDS.minLng + fx * (MAP_BOUNDS.maxLng - MAP_BOUNDS.minLng);
    const area = nearestArea(nextLat, nextLng);
    onPick(area.lat + (nextLat - area.lat) * 0.35, area.lng + (nextLng - area.lng) * 0.35, area.name);
  };

  return (
    <div className={cn('area-map', interactive && 'is-interactive', approximate && 'is-approximate', className)}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        role={interactive ? 'application' : 'img'}
        aria-label={interactive ? 'Map — tap to move your location pin' : approximate ? 'Approximate area map' : 'Location map'}
        onClick={handleClick}
      >
        <defs>
          <pattern id="mapdots" width="14" height="14" patternUnits="userSpaceOnUse">
            <circle cx="2" cy="2" r="1" fill="#D8D2C2" />
          </pattern>
          <filter id="pinshadow" x="-60%" y="-60%" width="220%" height="220%">
            <feDropShadow dx="0" dy="3" stdDeviation="3" floodColor="#13241D" floodOpacity="0.28" />
          </filter>
        </defs>
        <rect width={W} height={H} fill="#ECE8DC" />
        <rect width={W} height={H} fill="url(#mapdots)" opacity=".55" />

        {/* Parks and green cover */}
        <path d="M78 22 C 130 6, 198 18, 226 48 C 246 72, 214 102, 168 104 C 128 106, 92 84, 78 22Z" fill="#CFE0CE" />
        <path d="M226 128 C 262 110, 324 118, 332 148 C 340 178, 300 194, 256 188 C 220 182, 208 150, 226 128Z" fill="#D5E3D1" />
        <path d="M420 12 C 470 4, 520 16, 540 44 C 520 64, 470 62, 438 48 C 418 38, 408 20, 420 12Z" fill="#CFE0CE" />
        <path d="M30 202 C 80 192, 136 204, 168 232 C 130 250, 72 250, 32 238Z" fill="#D5E3D1" />
        <path d="M450 142 C 490 130, 540 150, 552 192 C 520 208, 468 198, 444 176 C 434 162, 438 148, 450 142Z" fill="#D5E3D1" />

        {/* River / water body on the east edge */}
        <path d="M566 -10 C 552 52, 578 110, 562 178 C 556 206, 572 240, 590 270 L 620 270 L 620 -10 Z" fill="#C9DFE4" opacity=".85" />
        <path d="M578 10 C 566 66, 590 122, 574 190 C 568 214, 580 240, 596 266" stroke="#EAF4F5" strokeWidth="3" fill="none" opacity=".8" />

        {/* Road network */}
        <g fill="none" strokeLinecap="round" strokeLinejoin="round">
          <path d="M-10 142 C 90 128, 190 130, 300 112 C 390 96, 480 98, 610 72" stroke="#D7D0BF" strokeWidth="11" />
          <path d="M-10 142 C 90 128, 190 130, 300 112 C 390 96, 480 98, 610 72" stroke="#FBF8F1" strokeWidth="7" />
          <path d="M-10 78 C 110 82, 190 70, 286 94 C 398 122, 470 142, 610 132" stroke="#D7D0BF" strokeWidth="8" />
          <path d="M-10 78 C 110 82, 190 70, 286 94 C 398 122, 470 142, 610 132" stroke="#FBF8F1" strokeWidth="5" />
          <path d="M120 -10 C 142 60, 168 130, 196 200 C 210 232, 228 252, 250 272" stroke="#D7D0BF" strokeWidth="8" />
          <path d="M120 -10 C 142 60, 168 130, 196 200 C 210 232, 228 252, 250 272" stroke="#FBF8F1" strokeWidth="5" />
          <path d="M342 -10 C 330 54, 320 118, 354 190 C 372 224, 404 250, 430 272" stroke="#D7D0BF" strokeWidth="9" />
          <path d="M342 -10 C 330 54, 320 118, 354 190 C 372 224, 404 250, 430 272" stroke="#FBF8F1" strokeWidth="5.5" />
          <path d="M504 -10 C 496 50, 488 96, 470 154 C 458 194, 436 238, 448 272" stroke="#D7D0BF" strokeWidth="7" />
          <path d="M504 -10 C 496 50, 488 96, 470 154 C 458 194, 436 238, 448 272" stroke="#FBF8F1" strokeWidth="4" />
          <path d="M-10 210 C 110 198, 240 218, 340 210 C 420 202, 520 220, 610 200" stroke="#D7D0BF" strokeWidth="6" />
          <path d="M-10 210 C 110 198, 240 218, 340 210 C 420 202, 520 220, 610 200" stroke="#FBF8F1" strokeWidth="3.5" />
          <path d="M-10 28 C 100 48, 240 30, 360 44 C 450 54, 540 40, 610 22" stroke="#FBF8F1" strokeWidth="3.5" />
          {/* Minor lanes */}
          <path d="M250 70 L 286 150 M 60 156 L 150 110 M 388 52 L 430 152 M 418 210 L 540 176 M 300 250 L 388 200" stroke="#FBF8F1" strokeWidth="2.4" opacity=".9" />
        </g>

        {markers.map((m, i) => {
          const p = pointFor(m.lat, m.lng);
          const tone = m.tone ?? 'emerald';
          return (
            <g key={`${m.lat}-${m.lng}-${i}`} className={`map-marker map-marker--${tone}`}>
              <circle cx={p.x} cy={p.y} r="11" className="map-marker__halo" />
              <circle cx={p.x} cy={p.y} r="5" className="map-marker__dot" />
            </g>
          );
        })}

        {showLabels && (
          <g className="area-map__labels">
            {AREAS.map((a) => {
              const p = pointFor(a.lat, a.lng);
              const o = LABEL_OFFSETS[a.name] ?? { dx: 0, dy: 18, anchor: 'middle' as const };
              return (
                <g key={a.name}>
                  <circle cx={p.x} cy={p.y} r="2.6" fill="#7A857D" />
                  <text
                    x={p.x + o.dx}
                    y={p.y + o.dy}
                    textAnchor={o.anchor}
                    fontSize="9.5"
                    fontWeight="600"
                    fill="#5B6961"
                    letterSpacing=".2"
                    style={{ paintOrder: 'stroke', stroke: '#ECE8DC', strokeWidth: 3, strokeLinejoin: 'round' }}
                  >
                    {a.name}
                  </text>
                </g>
              );
            })}
          </g>
        )}
      </svg>

      {approximate ? (
        <div
          className="area-map__approx"
          style={{ left: `${(pin.x / W) * 100}%`, top: `${(pin.y / H) * 100}%` }}
          aria-hidden
        >
          <span className="area-map__approx-ring" />
          <span className="area-map__approx-dot" />
        </div>
      ) : (
        <div
          className="area-map__pin"
          style={{ left: `${(pin.x / W) * 100}%`, top: `${(pin.y / H) * 100}%` }}
          aria-hidden
        >
          <svg width="34" height="42" viewBox="0 0 34 42">
            <path d="M17 1C8.2 1 1 8.1 1 16.9 1 28.4 17 41 17 41s16-12.6 16-24.1C33 8.1 25.8 1 17 1Z" fill="#14634E" stroke="#FBF7EF" strokeWidth="2.4" />
            <circle cx="17" cy="16.5" r="5.6" fill="#FBF7EF" />
          </svg>
        </div>
      )}
    </div>
  );
}

export function LocationPicker({
  area,
  address,
  lat,
  lng,
  onChange,
}: {
  area: string;
  address: string;
  lat: number;
  lng: number;
  onChange: (patch: { area?: string; address?: string; lat?: number; lng?: number }) => void;
}) {
  const [locating, setLocating] = useState(false);

  const useMyLocation = () => {
    setLocating(true);
    window.setTimeout(() => {
      const home = AREAS.find((a) => a.name === area) ?? AREAS[0];
      onChange({ area: home.name, lat: home.lat, lng: home.lng });
      setLocating(false);
    }, 700);
  };

  return (
    <div className="location-picker">
      <div className="location-picker__map">
        <AreaMap
          lat={lat}
          lng={lng}
          interactive
          onPick={(nextLat, nextLng, nextArea) => onChange({ lat: nextLat, lng: nextLng, area: nextArea })}
        />
        <button type="button" className="map-chip map-chip--locate" onClick={useMyLocation} disabled={locating}>
          <LocateFixed size={15} />
          {locating ? 'Finding you…' : 'Use my location'}
        </button>
        <span className="map-chip map-chip--privacy">
          <Navigation size={13} /> Tap the map to adjust
        </span>
      </div>
      <div className="location-picker__fields">
        <div className="field">
          <label className="field__label" htmlFor="loc-area">
            Neighbourhood
          </label>
          <div className="input-wrap">
            <MapPin size={16} className="input-wrap__icon" />
            <select
              id="loc-area"
              className="input select input--with-icon"
              value={area}
              onChange={(e) => {
                const next = AREAS.find((a) => a.name === e.target.value);
                onChange({ area: e.target.value, lat: next?.lat ?? lat, lng: next?.lng ?? lng });
              }}
            >
              {AREAS.map((a) => (
                <option key={a.name} value={a.name}>
                  {a.name}, New Delhi
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="field">
          <label className="field__label" htmlFor="loc-address">
            Flat, house or landmark
          </label>
          <input
            id="loc-address"
            className="input"
            value={address}
            placeholder="e.g. A-18, Ground Floor, near the park"
            onChange={(e) => onChange({ address: e.target.value })}
          />
          <p className="field__hint">Only shared after you confirm a volunteer — never on the public feed.</p>
        </div>
      </div>
    </div>
  );
}

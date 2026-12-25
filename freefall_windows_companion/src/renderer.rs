//! Per-pixel premultiplied ARGB software renderer for Freefall's Drop companion.
//! Draws the exact macOS SwiftUI `DropShape`:
//!   circle radius 9 centered at (16, 16) in 28x28 box + tangent tip at (3, 3),
//!   3-stop diagonal gradient, glossy white highlight, white 1.6px outline,
//!   drop shadow, breathing float, shimmer band, state glyphs, and fading trail.

use crate::flight::{Flight, Point};
use crate::theme::{BuddyState, BREATH_PERIOD_S, DROP_SIZE, DROP_TIP_X, DROP_TIP_Y, LANDED_GREEN};

pub struct FrameBuffer {
    pub width: usize,
    pub height: usize,
    /// Premultiplied BGRA bytes (matches Win32 32-bit DIB section directly).
    pub bgra: Vec<u8>,
}

impl FrameBuffer {
    pub fn new(width: usize, height: usize) -> Self {
        Self {
            width,
            height,
            bgra: vec![0u8; width * height * 4],
        }
    }

    pub fn clear(&mut self) {
        self.bgra.fill(0);
    }

    #[inline]
    pub fn blend_pixel(&mut self, x: i32, y: i32, rgb: [u8; 3], alpha: f64) {
        if x < 0 || y < 0 || x >= self.width as i32 || y >= self.height as i32 || alpha <= 0.001 {
            return;
        }
        let a = alpha.clamp(0.0, 1.0);
        let idx = ((y as usize) * self.width + (x as usize)) * 4;
        let db = self.bgra[idx] as f64 / 255.0;
        let dg = self.bgra[idx + 1] as f64 / 255.0;
        let dr = self.bgra[idx + 2] as f64 / 255.0;
        let da = self.bgra[idx + 3] as f64 / 255.0;

        let sr = rgb[0] as f64 / 255.0;
        let sg = rgb[1] as f64 / 255.0;
        let sb = rgb[2] as f64 / 255.0;

        let out_a = a + da * (1.0 - a);
        let out_r = sr * a + dr * (1.0 - a);
        let out_g = sg * a + dg * (1.0 - a);
        let out_b = sb * a + db * (1.0 - a);

        self.bgra[idx] = (out_b.clamp(0.0, 1.0) * 255.0) as u8;
        self.bgra[idx + 1] = (out_g.clamp(0.0, 1.0) * 255.0) as u8;
        self.bgra[idx + 2] = (out_r.clamp(0.0, 1.0) * 255.0) as u8;
        self.bgra[idx + 3] = (out_a.clamp(0.0, 1.0) * 255.0) as u8;
    }

    pub fn draw_circle_filled(&mut self, cx: f64, cy: f64, r: f64, rgb: [u8; 3], alpha: f64) {
        let min_x = (cx - r - 1.5).floor() as i32;
        let max_x = (cx + r + 1.5).ceil() as i32;
        let min_y = (cy - r - 1.5).floor() as i32;
        let max_y = (cy + r + 1.5).ceil() as i32;
        for y in min_y..=max_y {
            for x in min_x..=max_x {
                let d = ((x as f64 + 0.5 - cx).powi(2) + (y as f64 + 0.5 - cy).powi(2)).sqrt();
                let cov = (r + 0.5 - d).clamp(0.0, 1.0);
                if cov > 0.0 {
                    self.blend_pixel(x, y, rgb, alpha * cov);
                }
            }
        }
    }

    pub fn draw_circle_ring(&mut self, cx: f64, cy: f64, r: f64, thickness: f64, rgb: [u8; 3], alpha: f64) {
        let half = thickness * 0.5;
        let min_x = (cx - r - half - 1.5).floor() as i32;
        let max_x = (cx + r + half + 1.5).ceil() as i32;
        let min_y = (cy - r - half - 1.5).floor() as i32;
        let max_y = (cy + r + half + 1.5).ceil() as i32;
        for y in min_y..=max_y {
            for x in min_x..=max_x {
                let d = ((x as f64 + 0.5 - cx).powi(2) + (y as f64 + 0.5 - cy).powi(2)).sqrt();
                let cov = (half + 0.5 - (d - r).abs()).clamp(0.0, 1.0);
                if cov > 0.0 {
                    self.blend_pixel(x, y, rgb, alpha * cov);
                }
            }
        }
    }

    /// Signed distance to macOS `DropShape` in local 28x28 space (negative = inside).
    #[inline]
    fn drop_sdf(px: f64, py: f64) -> f64 {
        // Circle: center (16, 16), radius 9
        let dc = ((px - 16.0).powi(2) + (py - 16.0).powi(2)).sqrt() - 9.0;
        // Triangle formed by tip (3, 3) and tangent points (18.43, 7.34), (7.34, 18.43)
        let dt = sd_triangle(px, py, (3.0, 3.0), (18.43, 7.34), (7.34, 18.43));
        dc.min(dt)
    }

    pub fn draw_companion(
        &mut self,
        state: BuddyState,
        pos: Point,
        tilt_deg: f64,
        scale: f64,
        now: f64,
        mic_level: f64,
        burst_age: Option<f64>,
        flight: Option<&Flight>,
        origin: Point,
    ) {
        let (_, c_mid, _) = state.body_gradient();

        // 1. Flight trail samples behind the Drop
        if let Some(f) = flight {
            for dot in f.trail(now) {
                self.draw_circle_filled(
                    dot.point.x - origin.x,
                    dot.point.y - origin.y,
                    dot.diameter * 0.5,
                    c_mid,
                    dot.opacity,
                );
            }
        }

        let breath = (2.0 * std::f64::consts::PI * now / BREATH_PERIOD_S).sin();
        let total_scale = scale * (1.0 + 0.035 * breath) * 1.15; // crisp DPI-balanced presence
        let lx = pos.x - origin.x;
        let ly = pos.y - origin.y - 1.5 * breath;
        let gcx = lx + (16.0 - DROP_TIP_X) * total_scale;
        let gcy = ly + (16.0 - DROP_TIP_Y) * total_scale;

        // 1b. Listening concentric rings (matches BuddyViews.swift lines 76-90)
        if state == BuddyState::Listening {
            let lv = mic_level.clamp(0.0, 1.0);
            let r_base = 11.0 * total_scale;
            let wave = 0.5 + 0.5 * (2.0 * std::f64::consts::PI * now / 1.2).sin();
            let eff_lv = lv.max(0.18 * wave);
            self.draw_circle_ring(gcx, gcy, r_base * (1.0 + eff_lv * 0.9), 1.6, c_mid, 0.55);
            self.draw_circle_ring(gcx, gcy, r_base * (1.3 + eff_lv * 1.3), 1.2, c_mid, 0.24);
        }

        // 2. Done burst ring (green expanding pulse)
        if let Some(age) = burst_age {
            if age < 0.6 {
                let k = age / 0.6;
                self.draw_circle_ring(gcx, gcy, 11.0 * total_scale * (0.6 + 1.6 * k), 2.2, LANDED_GREEN, 0.55 * (1.0 - k));
            }
        }

        // 3. Soft glow shadow under the Drop
        let (c_hi, c_main, c_deep) = state.body_gradient();
        let scx = lx + (16.0 - DROP_TIP_X) * total_scale;
        let scy = ly + (16.0 - DROP_TIP_Y) * total_scale + 4.5;
        self.draw_circle_filled(scx, scy, 14.0 * total_scale, c_main, 0.24);
        self.draw_circle_filled(scx, scy, 9.5 * total_scale, c_main, 0.18);

        // 4. Drop body rasterized with 2D rotation around tip (3, 3) + 3-stop gradient + white stroke
        let rad = (-tilt_deg).to_radians();
        let cos_r = rad.cos();
        let sin_r = rad.sin();
        let span = (DROP_SIZE * total_scale * 1.6) as i32;
        let min_x = (lx as i32) - span;
        let max_x = (lx as i32) + span;
        let min_y = (ly as i32) - span;
        let max_y = (ly as i32) + span;

        for y in min_y..=max_y {
            for x in min_x..=max_x {
                let vx = (x as f64 + 0.5 - lx) / total_scale;
                let vy = (y as f64 + 0.5 - ly) / total_scale;
                let ux = vx * cos_r - vy * sin_r + DROP_TIP_X;
                let uy = vx * sin_r + vy * cos_r + DROP_TIP_Y;

                let d = Self::drop_sdf(ux, uy);
                if d > 1.8 {
                    continue;
                }
                let fill_cov = (0.6 - d).clamp(0.0, 1.0);
                if fill_cov > 0.0 {
                    // Diagonal gradient (top-left -> bottom-right)
                    let t = ((ux + uy) / 56.0).clamp(0.0, 1.0);
                    let col = if t < 0.5 {
                        lerp_rgb(c_hi, c_main, t * 2.0)
                    } else {
                        lerp_rgb(c_main, c_deep, (t - 0.5) * 2.0)
                    };
                    self.blend_pixel(x, y, col, fill_cov);

                    // Thinking shimmer band (sweeps every 1.1s at ~25 deg, matching BuddyViews.swift)
                    if state == BuddyState::Thinking {
                        let phase = (now % 1.1) / 1.1;
                        let band_x = -24.0 + 48.0 * phase;
                        let proj = (ux - 14.0) * 0.906 + (uy - 14.0) * 0.422;
                        let dist_band = (proj - (band_x - 2.0)).abs();
                        if dist_band < 7.0 {
                            let s = 1.0 - dist_band / 7.0;
                            self.blend_pixel(x, y, [255, 255, 255], 0.55 * s * s * fill_cov);
                        }
                    }

                    // Glossy white highlight ellipse at (12.5, 12.5)
                    let hx = (ux - 12.5) * 0.707 + (uy - 12.5) * 0.707;
                    let hy = -(ux - 12.5) * 0.707 + (uy - 12.5) * 0.707;
                    let hd = (hx / 4.5).powi(2) + (hy / 3.0).powi(2);
                    if hd < 1.0 {
                        self.blend_pixel(x, y, [255, 255, 255], 0.35 * (1.0 - hd) * fill_cov);
                    }
                }
                // Crisp white border (1.6px)
                let stroke_cov = (0.85 - d.abs()).clamp(0.0, 1.0);
                if stroke_cov > 0.0 {
                    self.blend_pixel(x, y, [255, 255, 255], 0.95 * stroke_cov);
                }
            }
        }

        // 5. Inner state glyph (pause bars, checkmark, or "!")
        match state {
            BuddyState::Paused | BuddyState::Waiting => {
                for ox in [-2.6, 2.6] {
                    self.draw_rect(gcx + ox - 1.1, gcy - 3.6, 2.2, 7.2, [255, 255, 255], 0.95);
                }
            }
            BuddyState::Error => {
                self.draw_rect(gcx - 1.0, gcy - 4.2, 2.0, 5.2, [255, 255, 255], 0.98);
                self.draw_circle_filled(gcx, gcy + 3.0, 1.2, [255, 255, 255], 0.98);
            }
            BuddyState::Done => {
                self.draw_line(gcx - 3.5, gcy + 0.2, gcx - 0.8, gcy + 2.8, 1.9, [255, 255, 255], 0.98);
                self.draw_line(gcx - 0.8, gcy + 2.8, gcx + 4.0, gcy - 2.6, 1.9, [255, 255, 255], 0.98);
            }
            _ => {}
        }
    }

    fn draw_rect(&mut self, x: f64, y: f64, w: f64, h: f64, rgb: [u8; 3], alpha: f64) {
        for py in (y.floor() as i32)..=((y + h).ceil() as i32) {
            for px in (x.floor() as i32)..=((x + w).ceil() as i32) {
                self.blend_pixel(px, py, rgb, alpha);
            }
        }
    }

    fn draw_line(&mut self, x0: f64, y0: f64, x1: f64, y1: f64, width: f64, rgb: [u8; 3], alpha: f64) {
        let steps = ((x1 - x0).hypot(y1 - y0) * 2.0).max(1.0) as usize;
        for i in 0..=steps {
            let t = i as f64 / steps as f64;
            self.draw_circle_filled(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width * 0.5, rgb, alpha);
        }
    }
}

#[inline]
fn lerp_rgb(a: [u8; 3], b: [u8; 3], t: f64) -> [u8; 3] {
    [
        (a[0] as f64 + (b[0] as f64 - a[0] as f64) * t) as u8,
        (a[1] as f64 + (b[1] as f64 - a[1] as f64) * t) as u8,
        (a[2] as f64 + (b[2] as f64 - a[2] as f64) * t) as u8,
    ]
}

#[inline]
fn sd_triangle(px: f64, py: f64, p0: (f64, f64), p1: (f64, f64), p2: (f64, f64)) -> f64 {
    let e0 = (p1.0 - p0.0, p1.1 - p0.1);
    let e1 = (p2.0 - p1.0, p2.1 - p1.1);
    let e2 = (p0.0 - p2.0, p0.1 - p2.1);
    let v0 = (px - p0.0, py - p0.1);
    let v1 = (px - p1.0, py - p1.1);
    let v2 = (px - p2.0, py - p2.1);
    let dot = |a: (f64, f64), b: (f64, f64)| a.0 * b.0 + a.1 * b.1;
    let clamp = |x: f64| x.clamp(0.0, 1.0);
    let pq0 = (v0.0 - e0.0 * clamp(dot(v0, e0) / dot(e0, e0)), v0.1 - e0.1 * clamp(dot(v0, e0) / dot(e0, e0)));
    let pq1 = (v1.0 - e1.0 * clamp(dot(v1, e1) / dot(e1, e1)), v1.1 - e1.1 * clamp(dot(v1, e1) / dot(e1, e1)));
    let pq2 = (v2.0 - e2.0 * clamp(dot(v2, e2) / dot(e2, e2)), v2.1 - e2.1 * clamp(dot(v2, e2) / dot(e2, e2)));
    let s = (e0.0 * e2.1 - e0.1 * e2.0).signum();
    let d0 = (dot(pq0, pq0), s * (v0.0 * e0.1 - v0.1 * e0.0));
    let d1 = (dot(pq1, pq1), s * (v1.0 * e1.1 - v1.1 * e1.0));
    let d2 = (dot(pq2, pq2), s * (v2.0 * e2.1 - v2.1 * e2.0));
    let dm = (d0.0.min(d1.0).min(d2.0), d0.1.min(d1.1).min(d2.1));
    -dm.0.sqrt() * dm.1.signum()
}

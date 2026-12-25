//! 1:1 port of Freefall macOS `Flight.swift` quadratic Bezier flight physics.

use crate::theme::{arc_lift, flight_duration, MAX_TILT_DEG, TRAIL_SAMPLES, TRAIL_STEP_S};

#[derive(Debug, Clone, Copy)]
pub struct Point {
    pub x: f64,
    pub y: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct Pose {
    pub point: Point,
    pub tilt_deg: f64,
    pub scale: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct TrailDot {
    pub point: Point,
    pub diameter: f64,
    pub opacity: f64,
}

#[derive(Debug, Clone)]
pub struct Flight {
    pub start: Point,
    pub control: Point,
    pub end: Point,
    pub duration: f64,
    pub start_time: f64,
}

impl Flight {
    pub fn plan(start: Point, end: Point, now: f64, speed_factor: f64) -> Self {
        let dx = end.x - start.x;
        let dy = end.y - start.y;
        let dist = (dx * dx + dy * dy).sqrt().max(0.001);
        let mid = Point {
            x: (start.x + end.x) * 0.5,
            y: (start.y + end.y) * 0.5,
        };
        // Normal pointing upward on screen (negative Y in Windows & Quartz).
        let mut nx = -dy / dist;
        let mut ny = dx / dist;
        if ny > 0.0 || (ny == 0.0 && nx > 0.0) {
            nx = -nx;
            ny = -ny;
        }
        let lift = arc_lift(dist);
        Self {
            start,
            control: Point {
                x: mid.x + nx * lift,
                y: mid.y + ny * lift,
            },
            end,
            duration: flight_duration(dist, speed_factor),
            start_time: now,
        }
    }

    pub fn ease_in_out_cubic(u: f64) -> f64 {
        if u < 0.5 {
            4.0 * u * u * u
        } else {
            1.0 - (-2.0 * u + 2.0).powi(3) * 0.5
        }
    }

    pub fn progress(&self, now: f64) -> f64 {
        ((now - self.start_time) / self.duration).clamp(0.0, 1.0)
    }

    pub fn finished(&self, now: f64) -> bool {
        now >= self.start_time + self.duration
    }

    pub fn point(&self, e: f64) -> Point {
        let a = (1.0 - e) * (1.0 - e);
        let b = 2.0 * (1.0 - e) * e;
        let c = e * e;
        Point {
            x: a * self.start.x + b * self.control.x + c * self.end.x,
            y: a * self.start.y + b * self.control.y + c * self.end.y,
        }
    }

    pub fn tangent(&self, e: f64) -> Point {
        Point {
            x: 2.0 * (1.0 - e) * (self.control.x - self.start.x)
                + 2.0 * e * (self.end.x - self.control.x),
            y: 2.0 * (1.0 - e) * (self.control.y - self.start.y)
                + 2.0 * e * (self.end.y - self.control.y),
        }
    }

    pub fn pose(&self, now: f64) -> Pose {
        let u = self.progress(now);
        let e = Self::ease_in_out_cubic(u);
        let tan = self.tangent(e);
        // Rotate toward travel; Drop tip points up-left (-135 deg) at rest.
        let mut angle = tan.y.atan2(tan.x).to_degrees() + 135.0;
        while angle > 180.0 {
            angle -= 360.0;
        }
        while angle < -180.0 {
            angle += 360.0;
        }
        let w = (std::f64::consts::PI * u).sin();
        Pose {
            point: self.point(e),
            tilt_deg: (angle * w).clamp(-MAX_TILT_DEG, MAX_TILT_DEG),
            scale: 1.0 + 0.12 * w,
        }
    }

    pub fn trail(&self, now: f64) -> Vec<TrailDot> {
        if self.finished(now) {
            return Vec::new();
        }
        let mut out = Vec::with_capacity(TRAIL_SAMPLES);
        for i in 1..=TRAIL_SAMPLES {
            let t = now - (i as f64) * TRAIL_STEP_S;
            if t <= self.start_time {
                break;
            }
            let k = ((i - 1) as f64) / ((TRAIL_SAMPLES - 1) as f64);
            let e = Self::ease_in_out_cubic(self.progress(t));
            out.push(TrailDot {
                point: self.point(e),
                diameter: 7.0 - 6.0 * k,
                opacity: 0.45 * (1.0 - k),
            });
        }
        out
    }
}

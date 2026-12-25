//! 1:1 port of Freefall macOS `Theme.swift` design tokens.

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BuddyState {
    Idle,
    Listening,
    Thinking,
    Working,
    Waiting,
    Paused,
    Error,
    Done,
}

impl BuddyState {
    pub fn from_str(s: &str) -> Self {
        match s.trim().to_lowercase().as_str() {
            "listening" | "استماع" => Self::Listening,
            "thinking" | "تفكير" => Self::Thinking,
            "working" | "يعمل" => Self::Working,
            "waiting" | "waiting for you" => Self::Waiting,
            "paused" | "موقف" => Self::Paused,
            "error" | "خطأ" => Self::Error,
            "done" | "جاهز" | "تم" => Self::Done,
            _ => Self::Idle,
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            Self::Idle => "",
            Self::Listening => "Listening",
            Self::Thinking => "Thinking",
            Self::Working => "Working",
            Self::Waiting => "Waiting for you",
            Self::Paused => "Paused",
            Self::Error => "Error",
            Self::Done => "Done",
        }
    }

    pub fn body_gradient(self) -> ([u8; 3], [u8; 3], [u8; 3]) {
        match self {
            Self::Waiting | Self::Paused => (
                [0xFF, 0xCC, 0x55],
                [0xFF, 0xBB, 0x2E], // Palette.hold
                [0xE8, 0xA0, 0x10], // Palette.holdDeep
            ),
            Self::Error => (
                [0xFF, 0x6E, 0x8A],
                [0xFF, 0x55, 0x77], // Palette.cutaway
                [0xE3, 0x36, 0x5A],
            ),
            _ => (
                [0xFF, 0x9C, 0x73], // Palette.canopyHi
                [0xFF, 0x72, 0x46], // Palette.canopy
                [0xF0, 0x58, 0x2B], // Palette.canopyDeep
            ),
        }
    }

    pub fn dot_color(self) -> [u8; 3] {
        match self {
            Self::Waiting | Self::Paused => [0xFF, 0xBB, 0x2E],
            Self::Error => [0xFF, 0x55, 0x77],
            Self::Done => [0x38, 0xC9, 0x8B],
            _ => [0xFF, 0x72, 0x46],
        }
    }
}

pub const DROP_SIZE: f64 = 28.0;
pub const DROP_TIP_X: f64 = 3.0;
pub const DROP_TIP_Y: f64 = 3.0;
pub const BREATH_PERIOD_S: f64 = 3.6;
pub const TRAIL_SAMPLES: usize = 12;
pub const TRAIL_STEP_S: f64 = 0.022;
pub const MAX_TILT_DEG: f64 = 40.0;
pub const PILL_SURFACE: [u8; 3] = [0x1D, 0x1F, 0x26];
pub const LANDED_GREEN: [u8; 3] = [0x38, 0xC9, 0x8B];
pub const SKY_BLUE: [u8; 3] = [0x7E, 0xAF, 0xFF];

pub fn arc_lift(distance: f64) -> f64 {
    (distance * 0.22).min(110.0)
}

pub fn flight_duration(distance: f64, speed_factor: f64) -> f64 {
    (distance / 900.0).clamp(0.55, 1.2) / speed_factor.max(0.2)
}

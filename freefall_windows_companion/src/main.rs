//! Freefall Drop — Native Windows Rust Companion (1:1 macOS Freefall Drop parity).
//!
//! Creates a topmost, click-through, per-pixel premultiplied alpha layered window
//! via Win32 `UpdateLayeredWindow` and exposes a local HTTP control API on
//! `127.0.0.1:8766` so Samir AI can fly the Drop, switch states, and trigger bursts.

mod flight;
mod renderer;
mod theme;

use std::io::{Read, Write};
use std::net::TcpListener;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use windows_sys::Win32::Foundation::{COLORREF, HINSTANCE, HWND, LPARAM, LRESULT, POINT, SIZE, WPARAM};
use windows_sys::Win32::Graphics::Gdi::{
    CreateCompatibleDC, CreateDIBSection, DeleteDC, DeleteObject, GetDC, ReleaseDC, SelectObject,
    AC_SRC_ALPHA, AC_SRC_OVER, BITMAPINFO, BITMAPINFOHEADER, BI_RGB, BLENDFUNCTION, DIB_RGB_COLORS,
    RGBQUAD,
};
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::UI::HiDpi::{
    SetProcessDpiAwarenessContext, DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2,
};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DefWindowProcW, DispatchMessageW, GetSystemMetrics, PeekMessageW,
    PostQuitMessage, RegisterClassW, TranslateMessage, UpdateLayeredWindow, CS_HREDRAW, CS_VREDRAW,
    HWND_TOPMOST, MSG, PM_REMOVE, SM_CXSCREEN, SM_CYSCREEN, SW_SHOWNOACTIVATE, ULW_ALPHA, WNDCLASSW,
    WS_EX_LAYERED, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST, WS_EX_TRANSPARENT, WS_POPUP,
};

use flight::{Flight, Point};
use renderer::FrameBuffer;
use theme::BuddyState;

struct CompanionState {
    visible: bool,
    state: BuddyState,
    pos: Point,
    mic_level: f64,
    flight: Option<Flight>,
    burst_start: Option<f64>,
    quit: bool,
}

unsafe extern "system" fn wnd_proc(hwnd: HWND, msg: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    if msg == 0x0002 {
        PostQuitMessage(0);
        return 0;
    }
    DefWindowProcW(hwnd, msg, wparam, lparam)
}

fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

fn parse_query_num(body: &str, key: &str) -> Option<f64> {
    let needle = format!("\"{key}\"");
    let pos = body.find(&needle)?;
    let rest = &body[pos + needle.len()..];
    let colon = rest.find(':')?;
    let val_str = rest[colon + 1..].trim_start();
    let end = val_str
        .find(|c: char| !(c.is_ascii_digit() || c == '.' || c == '-'))
        .unwrap_or(val_str.len());
    val_str[..end].parse::<f64>().ok()
}

fn parse_query_str<'a>(body: &'a str, key: &str) -> Option<&'a str> {
    let needle = format!("\"{key}\"");
    let pos = body.find(&needle)?;
    let rest = &body[pos + needle.len()..];
    let colon = rest.find(':')?;
    let val = rest[colon + 1..].trim_start();
    if let Some(stripped) = val.strip_prefix('"') {
        let end = stripped.find('"')?;
        return Some(&stripped[..end]);
    }
    None
}

fn start_control_server(shared: Arc<Mutex<CompanionState>>, start: Instant) {
    thread::spawn(move || {
        let listener = match TcpListener::bind("127.0.0.1:8766") {
            Ok(l) => l,
            Err(_) => return,
        };
        for stream in listener.incoming().flatten() {
            let mut s = stream;
            let mut buf = [0u8; 2048];
            let n = s.read(&mut buf).unwrap_or(0);
            if n == 0 {
                continue;
            }
            let req = String::from_utf8_lossy(&buf[..n]);
            let first_line = req.lines().next().unwrap_or("");
            let body = req.split("\r\n\r\n").nth(1).unwrap_or("");
            let now = start.elapsed().as_secs_f64();

            let resp_json = {
                let mut st = shared.lock().unwrap();
                if first_line.starts_with("POST /fly") {
                    let x = parse_query_num(body, "x").unwrap_or(st.pos.x);
                    let y = parse_query_num(body, "y").unwrap_or(st.pos.y);
                    st.visible = true;
                    st.flight = Some(Flight::plan(st.pos, Point { x, y }, now, 1.0));
                    if let Some(ns) = parse_query_str(body, "state") {
                        st.state = BuddyState::from_str(ns);
                    }
                    r#"{"ok":true,"action":"fly"}"#.to_string()
                } else if first_line.starts_with("POST /state") {
                    if let Some(ns) = parse_query_str(body, "state") {
                        st.state = BuddyState::from_str(ns);
                        if st.state == BuddyState::Done {
                            st.burst_start = Some(now);
                        }
                    }
                    if let Some(lv) = parse_query_num(body, "mic_level") {
                        st.mic_level = lv.clamp(0.0, 1.0);
                    }
                    st.visible = true;
                    r#"{"ok":true,"action":"state"}"#.to_string()
                } else if first_line.starts_with("POST /show") {
                    st.visible = true;
                    r#"{"ok":true,"visible":true}"#.to_string()
                } else if first_line.starts_with("POST /hide") {
                    st.visible = false;
                    r#"{"ok":true,"visible":false}"#.to_string()
                } else if first_line.starts_with("POST /quit") {
                    st.quit = true;
                    r#"{"ok":true,"quit":true}"#.to_string()
                } else if first_line.starts_with("GET /status") {
                    format!(
                        r#"{{"ok":true,"engine":"freefall-drop-windows-rust","visible":{},"state":"{}","x":{:.1},"y":{:.1}}}"#,
                        st.visible,
                        st.state.label(),
                        st.pos.x,
                        st.pos.y
                    )
                } else {
                    r#"{"ok":true,"engine":"freefall-drop-windows-rust"}"#.to_string()
                }
            };

            let resp = format!(
                "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                resp_json.len(),
                resp_json
            );
            let _ = s.write_all(resp.as_bytes());
        }
    });
}

fn main() {
    unsafe {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        let screen_w = GetSystemMetrics(SM_CXSCREEN).max(800);
        let screen_h = GetSystemMetrics(SM_CYSCREEN).max(600);

        let hinst: HINSTANCE = GetModuleHandleW(std::ptr::null());
        let cls_name = wide("FreefallDropCompanionRust");
        let wc = WNDCLASSW {
            style: CS_HREDRAW | CS_VREDRAW,
            lpfnWndProc: Some(wnd_proc),
            cbClsExtra: 0,
            cbWndExtra: 0,
            hInstance: hinst,
            hIcon: std::ptr::null_mut(),
            hCursor: std::ptr::null_mut(),
            hbrBackground: std::ptr::null_mut(),
            lpszMenuName: std::ptr::null(),
            lpszClassName: cls_name.as_ptr(),
        };
        RegisterClassW(&wc);

        let title = wide("Freefall Drop");
        let hwnd = CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            cls_name.as_ptr(),
            title.as_ptr(),
            WS_POPUP,
            0,
            0,
            screen_w,
            screen_h,
            std::ptr::null_mut(),
            std::ptr::null_mut(),
            hinst,
            std::ptr::null(),
        );
        windows_sys::Win32::UI::WindowsAndMessaging::ShowWindow(hwnd, SW_SHOWNOACTIVATE);

        let start = Instant::now();
        let init_pos = Point {
            x: screen_w as f64 * 0.52,
            y: screen_h as f64 * 0.45,
        };
        let shared = Arc::new(Mutex::new(CompanionState {
            visible: true,
            state: BuddyState::Working,
            pos: init_pos,
            mic_level: 0.0,
            flight: Some(Flight::plan(
                Point {
                    x: screen_w as f64 * 0.28,
                    y: screen_h as f64 * 0.58,
                },
                init_pos,
                0.0,
                1.0,
            )),
            burst_start: None,
            quit: false,
        }));
        start_control_server(Arc::clone(&shared), start);

        let mut fb = FrameBuffer::new(screen_w as usize, screen_h as usize);
        let hdc_screen = GetDC(std::ptr::null_mut());
        let hdc_mem = CreateCompatibleDC(hdc_screen);
        let bmi = BITMAPINFO {
            bmiHeader: BITMAPINFOHEADER {
                biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                biWidth: screen_w,
                biHeight: -screen_h, // top-down DIB
                biPlanes: 1,
                biBitCount: 32,
                biCompression: BI_RGB,
                biSizeImage: 0,
                biXPelsPerMeter: 0,
                biYPelsPerMeter: 0,
                biClrUsed: 0,
                biClrImportant: 0,
            },
            bmiColors: [RGBQUAD {
                rgbBlue: 0,
                rgbGreen: 0,
                rgbRed: 0,
                rgbReserved: 0,
            }; 1],
        };
        let mut dib_bits: *mut core::ffi::c_void = std::ptr::null_mut();
        let hbm = CreateDIBSection(hdc_mem, &bmi, DIB_RGB_COLORS, &mut dib_bits, std::ptr::null_mut(), 0);
        let old_bm = SelectObject(hdc_mem, hbm);

        let mut msg: MSG = std::mem::zeroed();
        loop {
            while PeekMessageW(&mut msg, std::ptr::null_mut(), 0, 0, PM_REMOVE) != 0 {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
            let now = start.elapsed().as_secs_f64();
            fb.clear();

            let quit = {
                let mut st = shared.lock().unwrap();
                if st.visible {
                    let (pos, tilt, scale) = if let Some(ref f) = st.flight {
                        let pose = f.pose(now);
                        if f.finished(now) {
                            st.pos = f.end;
                            st.flight = None;
                        }
                        (pose.point, pose.tilt_deg, pose.scale)
                    } else {
                        (st.pos, 0.0, 1.0)
                    };
                    let burst_age = st.burst_start.map(|b| now - b);
                    fb.draw_companion(
                        st.state,
                        pos,
                        tilt,
                        scale,
                        now,
                        st.mic_level,
                        burst_age,
                        st.flight.as_ref(),
                        Point { x: 0.0, y: 0.0 },
                    );
                }
                st.quit
            };
            if quit {
                break;
            }

            std::ptr::copy_nonoverlapping(fb.bgra.as_ptr(), dib_bits as *mut u8, fb.bgra.len());
            let pt_dst = POINT { x: 0, y: 0 };
            let pt_src = POINT { x: 0, y: 0 };
            let sz = SIZE {
                cx: screen_w,
                cy: screen_h,
            };
            let blend = BLENDFUNCTION {
                BlendOp: AC_SRC_OVER as u8,
                BlendFlags: 0,
                SourceConstantAlpha: 255,
                AlphaFormat: AC_SRC_ALPHA as u8,
            };
            UpdateLayeredWindow(
                hwnd,
                hdc_screen,
                &pt_dst,
                &sz,
                hdc_mem,
                &pt_src,
                0 as COLORREF,
                &blend,
                ULW_ALPHA,
            );
            let _ = HWND_TOPMOST;
            thread::sleep(Duration::from_millis(16)); // ~60 FPS
        }

        SelectObject(hdc_mem, old_bm);
        DeleteObject(hbm);
        DeleteDC(hdc_mem);
        ReleaseDC(std::ptr::null_mut(), hdc_screen);
    }
}

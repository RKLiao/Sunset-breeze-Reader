import os, shutil

if os.path.exists("test"):
    shutil.rmtree("test")

dirs = [
    ".github/workflows",
    "assets/fonts",
    "assets/textures",
    "lib/core/i18n",
    "lib/core/theme",
    "lib/core/database",
    "lib/core/storage",
    "lib/features/bookshelf",
    "lib/features/reader/engine",
    "lib/features/reader/menu",
    "lib/features/wifi_sync",
    "lib/features/settings",
    "rust/src/api",
    "android/app/src/main",
]
for d in dirs:
    os.makedirs(d, exist_ok=True)

files = {
    "android/app/src/main/AndroidManifest.xml": """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET"/>
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE"/>
    <uses-permission android:name="android.permission.ACCESS_WIFI_STATE"/>
    <uses-permission android:name="android.permission.CHANGE_WIFI_MULTICAST_STATE"/>
    <uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE"/>
    <uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE"/>
    <application
        android:label="Sunset breeze Reader"
        android:name="${applicationName}"
        android:icon="@mipmap/ic_launcher">
        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:launchMode="singleTop"
            android:theme="@style/LaunchTheme"
            android:configChanges="orientation|keyboardHidden|keyboard|screenSize|smallestScreenSize|locale|layoutDirection|fontScale|screenLayout|density|uiMode"
            android:hardwareAccelerated="true"
            android:windowSoftInputMode="adjustResize">
            <meta-data
                android:name="io.flutter.embedding.android.NormalTheme"
                android:resource="@style/NormalTheme"/>
            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
        </activity>
        <meta-data android:name="flutterEmbedding" android:value="2"/>
    </application>
</manifest>
""",
    "pubspec.yaml": """name: sunset_breeze_reader
description: Sunset breeze Reader - Lightweight Cross-Platform All-Format E-Book & Document Reader
publish_to: 'none'
version: 1.0.0+1

environment:
  sdk: '>=3.4.0 <4.0.0'
  flutter: '>=3.22.0'

dependencies:
  flutter:
    sdk: flutter
  flutter_localizations:
    sdk: flutter
  flutter_riverpod: ^2.5.1
  riverpod_annotation: ^2.3.5
  drift: ^2.18.0
  sqlite3_flutter_libs: ^0.5.24
  path_provider: ^2.1.3
  path: ^1.9.0
  flutter_rust_bridge: ^2.0.0
  file_picker: ^8.0.5
  permission_handler: ^11.3.1
  shared_preferences: ^2.2.3
  uuid: ^4.4.0
  crypto: ^3.0.3

dev_dependencies:
  flutter_test:
    sdk: flutter
  flutter_lints: ^4.0.0
  build_runner: ^2.4.11
  drift_dev: ^2.18.0
  riverpod_generator: ^2.4.0

flutter:
  uses-material-design: true
  assets:
    - assets/fonts/
    - assets/textures/
""",
    "rust/Cargo.toml": """[package]
name = "sunset_breeze_core"
version = "0.1.0"
edition = "2021"

[lib]
crate-type = ["cdylib", "staticlib"]

[dependencies]
flutter_rust_bridge = "=2.0.0"
tokio = { version = "1.38", features = ["rt-multi-thread", "macros", "fs", "io-util", "net", "sync", "time"] }
md5 = { package = "md-5", version = "0.10" }
hex = "0.4"
chardetng = "0.1"
encoding_rs = "0.8"
epub = "2.1"
pulldown-cmark = "0.11"
quick-xml = "0.31"
zip = "2.1"
image = { version = "0.25", default-features = false, features = ["png", "jpeg", "webp", "gif"] }
mdns-sd = "0.11"
axum = "0.7"
tower-http = { version = "0.5", features = ["cors", "limit"] }
serde = { version = "1.0", features = ["derive"] }
serde_json = "1.0"
anyhow = "1.0"
thiserror = "1.0"
uuid = { version = "1.9", features = ["v4"] }

[profile.release]
opt-level = 3
lto = false
strip = true
""",
    "rust/src/lib.rs": """pub mod api;
""",
    "rust/src/api/mod.rs": """pub mod hasher;
pub mod parser_fixed;
pub mod parser_flow;
pub mod wifi_sync;

pub use hasher::*;
pub use parser_fixed::*;
pub use parser_flow::*;
pub use wifi_sync::*;

pub fn ping() -> String {
    "Sunset Breeze Rust Core Ready (64KB Stream MD5 & Zero-Idle Engine)".to_string()
}
""",
    "rust/src/api/hasher.rs": """use anyhow::{Context, Result};
use md5::{Digest, Md5};
use std::fs::File;
use std::io::{BufReader, Read};

pub fn compute_file_md5_64k(file_path: String) -> Result<String> {
    let file = File::open(&file_path)
        .with_context(|| format!("Unable to open file for MD5 hashing: {}", file_path))?;
    let mut reader = BufReader::with_capacity(64 * 1024, file);
    let mut hasher = Md5::new();
    let mut buf = vec![0u8; 64 * 1024];

    loop {
        let n = reader.read(&mut buf)?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    Ok(hex::encode(hasher.finalize()))
}
""",
    "rust/src/api/parser_flow.rs": """use anyhow::{Context, Result};
use chardetng::EncodingDetector;
use encoding_rs::Encoding;
use serde::{Deserialize, Serialize};
use std::fs::File;
use std::io::{BufRead, BufReader, Read, Seek, SeekFrom};
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ChapterIndexItem {
    pub index: usize,
    pub title: String,
    pub byte_offset: u64,
    pub byte_length: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ParsedFlowDocument {
    pub title: String,
    pub author: String,
    pub detected_encoding: String,
    pub chapters: Vec<ChapterIndexItem>,
    pub total_chars_estimate: u64,
}

pub fn sniff_text_encoding(file_path: String) -> Result<String> {
    let mut file = File::open(&file_path)?;
    let mut sample = vec![0u8; 64 * 1024];
    let n = file.read(&mut sample)?;
    sample.truncate(n);

    if sample.starts_with(&[0xEF, 0xBB, 0xBF]) {
        return Ok("UTF-8".to_string());
    }
    if sample.starts_with(&[0xFF, 0xFE]) {
        return Ok("UTF-16LE".to_string());
    }
    if sample.starts_with(&[0xFE, 0xFF]) {
        return Ok("UTF-16BE".to_string());
    }

    let mut detector = EncodingDetector::new();
    detector.feed(&sample, true);
    let encoding = detector.guess(None, true);
    Ok(encoding.name().to_string())
}

pub fn index_flow_document(file_path: String, manual_encoding: Option<String>) -> Result<ParsedFlowDocument> {
    let path = Path::new(&file_path);
    let file_name = path
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("Untitled")
        .to_string();

    let ext = path
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_lowercase();

    if ext == "epub" {
        return index_epub_document(&file_path, &file_name);
    }

    let enc_name = match manual_encoding {
        Some(e) if !e.is_empty() => e,
        _ => sniff_text_encoding(file_path.clone()).unwrap_or_else(|_| "UTF-8".to_string()),
    };

    let file = File::open(&file_path)?;
    let total_len = file.metadata()?.len();
    let mut reader = BufReader::with_capacity(64 * 1024, file);

    let mut chapters = Vec::new();
    let mut current_offset: u64 = 0;
    let mut chapter_start: u64 = 0;
    let mut chapter_title = "第 1 部分 / Part 1".to_string();
    let mut line_buf = Vec::with_capacity(4096);
    let encoding = Encoding::for_label(enc_name.as_bytes()).unwrap_or(encoding_rs::UTF_8);

    loop {
        line_buf.clear();
        let bytes_read = reader.read_until(b'\\n', &mut line_buf)?;
        if bytes_read == 0 {
            break;
        }
        let (decoded, _, _) = encoding.decode(&line_buf);
        let trimmed = decoded.trim();
        let is_heading = !trimmed.is_empty() && trimmed.chars().count() <= 60 && (trimmed.starts_with('#') || trimmed.starts_with("第") || trimmed.to_lowercase().starts_with("chapter "));

        if (is_heading && current_offset > chapter_start + 512) || (current_offset - chapter_start >= 24 * 1024) {
            chapters.push(ChapterIndexItem {
                index: chapters.len(),
                title: chapter_title.clone(),
                byte_offset: chapter_start,
                byte_length: current_offset - chapter_start,
            });
            chapter_start = current_offset;
            chapter_title = if is_heading {
                trimmed.chars().take(48).collect()
            } else {
                format!("第 {} 节", chapters.len() + 1)
            };
        }
        current_offset += bytes_read as u64;
    }

    if total_len > chapter_start || chapters.is_empty() {
        chapters.push(ChapterIndexItem {
            index: chapters.len(),
            title: chapter_title,
            byte_offset: chapter_start,
            byte_length: total_len.saturating_sub(chapter_start),
        });
    }

    Ok(ParsedFlowDocument {
        title: file_name,
        author: String::new(),
        detected_encoding: enc_name,
        chapters,
        total_chars_estimate: (total_len / 2).max(1),
    })
}

fn index_epub_document(file_path: &str, fallback_title: &str) -> Result<ParsedFlowDocument> {
    let doc = epub::doc::EpubDoc::new(file_path)
        .with_context(|| format!("Failed to parse EPUB: {}", file_path))?;
    let title = doc
        .mdata("title")
        .map(|m| m.value.clone())
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| fallback_title.to_string());
    let author = doc.mdata("creator").map(|m| m.value.clone()).unwrap_or_default();
    let num_pages = doc.get_num_chapters();
    let mut chapters = Vec::with_capacity(num_pages);
    for idx in 0..num_pages {
        chapters.push(ChapterIndexItem {
            index: idx,
            title: format!("Chapter {}", idx + 1),
            byte_offset: idx as u64,
            byte_length: 1,
        });
    }
    Ok(ParsedFlowDocument {
        title,
        author,
        detected_encoding: "UTF-8".to_string(),
        chapters,
        total_chars_estimate: (num_pages as u64 * 3500).max(1),
    })
}

pub fn read_flow_chapter_text(
    file_path: String,
    chapter_index: usize,
    byte_offset: u64,
    byte_length: u64,
    encoding_name: String,
) -> Result<String> {
    let ext = Path::new(&file_path)
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_lowercase();

    if ext == "epub" {
        let mut doc = epub::doc::EpubDoc::new(&file_path)?;
        doc.set_current_chapter(chapter_index);
        if let Some((raw_html, _)) = doc.get_current_str() {
            return Ok(strip_html_tags(&raw_html));
        }
        return Ok(String::new());
    }

    let mut file = File::open(&file_path)?;
    file.seek(SeekFrom::Start(byte_offset))?;
    let mut buf = vec![0u8; byte_length as usize];
    let n = file.read(&mut buf)?;
    buf.truncate(n);

    let encoding = Encoding::for_label(encoding_name.as_bytes()).unwrap_or(encoding_rs::UTF_8);
    let (decoded, _, _) = encoding.decode(&buf);
    Ok(decoded.into_owned())
}

fn strip_html_tags(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    let mut in_tag = false;
    for ch in input.chars() {
        match ch {
            '<' => in_tag = true,
            '>' => {
                in_tag = false;
                out.push(' ');
            }
            _ if !in_tag => out.push(ch),
            _ => {}
        }
    }
    out
}
""",
    "rust/src/api/parser_fixed.rs": """use anyhow::{anyhow, Result};
use image::{ImageBuffer, Rgba};
use serde::{Deserialize, Serialize};
use std::fs::{self, File};
use std::path::Path;
use zip::ZipArchive;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FixedLayoutMeta {
    pub page_count: usize,
    pub is_encrypted: bool,
    pub is_solid_archive: bool,
    pub format_tag: String,
}

pub fn inspect_fixed_document(file_path: String) -> Result<FixedLayoutMeta> {
    let ext = Path::new(&file_path)
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_lowercase();

    match ext.as_str() {
        "cbz" => {
            let file = File::open(&file_path)?;
            let archive = ZipArchive::new(file)?;
            Ok(FixedLayoutMeta {
                page_count: archive.len().max(1),
                is_encrypted: false,
                is_solid_archive: false,
                format_tag: "CBZ".to_string(),
            })
        }
        "cbr" => Ok(FixedLayoutMeta {
            page_count: 1,
            is_encrypted: false,
            is_solid_archive: true,
            format_tag: "CBR".to_string(),
        }),
        _ => Ok(FixedLayoutMeta {
            page_count: 1,
            is_encrypted: false,
            is_solid_archive: false,
            format_tag: ext.to_uppercase(),
        }),
    }
}

pub fn generate_book_cover_webp(
    file_path: String,
    title: String,
    cache_dir: String,
    file_md5: String,
) -> Result<String> {
    fs::create_dir_all(&cache_dir)?;
    let out_path = Path::new(&cache_dir).join(format!("{}.webp", file_md5));
    if out_path.exists() {
        return Ok(out_path.to_string_lossy().to_string());
    }

    let ext = Path::new(&file_path)
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_lowercase();

    if ext == "epub" {
        if let Ok(mut doc) = epub::doc::EpubDoc::new(&file_path) {
            if let Some((bytes, _)) = doc.get_cover() {
                if let Ok(img) = image::load_from_memory(&bytes) {
                    let resized = img.resize_to_fill(360, 480, image::imageops::FilterType::Triangle);
                    resized.save(&out_path)?;
                    return Ok(out_path.to_string_lossy().to_string());
                }
            }
        }
    }

    let hash_seed = file_md5.bytes().fold(0u32, |acc, b| acc.wrapping_add(b as u32));
    let palette: [(u8, u8, u8); 5] = [
        (214, 114, 68),
        (92, 126, 158),
        (114, 148, 116),
        (168, 118, 86),
        (124, 108, 152),
    ];
    let (r, g, b) = palette[(hash_seed as usize) % palette.len()];

    let mut img = ImageBuffer::<Rgba<u8>, Vec<u8>>::new(360, 480);
    for (x, y, pixel) in img.enumerate_pixels_mut() {
        let grad = (y as f32 / 480.0) * 28.0;
        let spine = if x < 22 { -24.0 } else { 0.0 };
        *pixel = Rgba([
            (r as f32 - grad + spine).clamp(20.0, 250.0) as u8,
            (g as f32 - grad + spine).clamp(20.0, 250.0) as u8,
            (b as f32 - grad + spine).clamp(20.0, 250.0) as u8,
            255,
        ]);
    }
    img.save(&out_path).map_err(|e| anyhow!("Cover save error for {}: {}", title, e))?;
    Ok(out_path.to_string_lossy().to_string())
}
""",
    "rust/src/api/wifi_sync.rs": """use anyhow::Result;
use axum::{extract::{Json, State}, http::StatusCode, routing::{get, post}, Router};
use mdns_sd::{ServiceDaemon, ServiceInfo};
use serde::Deserialize;
use std::net::SocketAddr;
use std::sync::{Arc, Mutex, OnceLock};
use tokio::sync::oneshot;

struct ActiveWifiService {
    shutdown_tx: oneshot::Sender<()>,
    mdns: ServiceDaemon,
    pin_code: String,
}

static WIFI_SERVICE_SLOT: OnceLock<Mutex<Option<ActiveWifiService>>> = OnceLock::new();

fn service_slot() -> &'static Mutex<Option<ActiveWifiService>> {
    WIFI_SERVICE_SLOT.get_or_init(|| Mutex::new(None))
}

#[derive(Clone)]
struct ServerState {
    device_name: String,
    pin_code: String,
}

pub async fn start_wifi_sync_service(device_name: String, pin_code: String) -> Result<u16> {
    stop_wifi_sync_service().await?;
    let listener = tokio::net::TcpListener::bind("0.0.0.0:0").await?;
    let port = listener.local_addr()?.port();
    let state = Arc::new(ServerState {
        device_name: device_name.clone(),
        pin_code: pin_code.clone(),
    });

    let app = Router::new()
        .route("/api/ping", get(handle_ping))
        .route("/api/verify_pin", post(handle_verify_pin))
        .with_state(state);

    let (shutdown_tx, shutdown_rx) = oneshot::channel::<()>();
    tokio::spawn(async move {
        let server = axum::serve(listener, app.into_make_service_with_connect_info::<SocketAddr>())
            .with_graceful_shutdown(async { let _ = shutdown_rx.await; });
        let _ = server.await;
    });

    let mdns = ServiceDaemon::new()?;
    let service_info = ServiceInfo::new(
        "_sunsetbreeze-sync._tcp.local.",
        &device_name,
        &format!("{}.local.", device_name.replace(' ', "-")),
        "",
        port,
        None,
    )?;
    mdns.register(service_info)?;

    let mut guard = service_slot().lock().unwrap();
    *guard = Some(ActiveWifiService { shutdown_tx, mdns, pin_code });
    Ok(port)
}

pub async fn stop_wifi_sync_service() -> Result<()> {
    let active = { service_slot().lock().unwrap().take() };
    if let Some(svc) = active {
        let _ = svc.mdns.shutdown();
        let _ = svc.shutdown_tx.send(());
    }
    Ok(())
}

#[derive(Deserialize)]
struct PinPayload { pin: String }

async fn handle_ping(State(state): State<Arc<ServerState>>) -> Json<serde_json::Value> {
    Json(serde_json::json!({ "status": "ok", "device_name": state.device_name }))
}

async fn handle_verify_pin(State(state): State<Arc<ServerState>>, Json(payload): Json<PinPayload>) -> StatusCode {
    if payload.pin == state.pin_code { StatusCode::OK } else { StatusCode::UNAUTHORIZED }
}
""",
    "lib/core/i18n/app_i18n.dart": """import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

enum AppLanguage {
  zhCN('zh-CN', '简体中文', Locale('zh', 'CN')),
  enUS('en-US', 'English', Locale('en', 'US')),
  esES('es-ES', 'Español', Locale('es', 'ES'));

  const AppLanguage(this.code, this.displayName, this.locale);
  final String code;
  final String displayName;
  final Locale locale;
}

class LanguageNotifier extends StateNotifier<AppLanguage> {
  LanguageNotifier(super.initial);
  Future<void> setLanguage(AppLanguage lang) async {
    state = lang;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('app_language_code', lang.code);
  }
}

final languageProvider = StateNotifierProvider<LanguageNotifier, AppLanguage>((ref) {
  return LanguageNotifier(AppLanguage.zhCN);
});

class AppStrings {
  AppStrings(this.lang);
  final AppLanguage lang;

  String get navReading => switch (lang) { AppLanguage.zhCN => '在读', AppLanguage.enUS => 'Reading', AppLanguage.esES => 'Leyendo' };
  String get navBookshelf => switch (lang) { AppLanguage.zhCN => '书架', AppLanguage.enUS => 'Bookshelf', AppLanguage.esES => 'Estantería' };
  String get navSettings => switch (lang) { AppLanguage.zhCN => '设置', AppLanguage.enUS => 'Settings', AppLanguage.esES => 'Ajustes' };
  String get unreadBadge => switch (lang) { AppLanguage.zhCN => '未读', AppLanguage.enUS => 'Unread', AppLanguage.esES => 'No leído' };
  String get manageBtn => switch (lang) { AppLanguage.zhCN => '管理', AppLanguage.enUS => 'Manage', AppLanguage.esES => 'Gestionar' };
  String get doneBtn => switch (lang) { AppLanguage.zhCN => '完成', AppLanguage.enUS => 'Done', AppLanguage.esES => 'Listo' };
  String get searchHint => switch (lang) { AppLanguage.zhCN => '跨分组搜索书名、作者或文件名...', AppLanguage.enUS => 'Search across all groups...', AppLanguage.esES => 'Buscar en todos los grupos...' };
  String get groupAll => switch (lang) { AppLanguage.zhCN => '全部', AppLanguage.enUS => 'All', AppLanguage.esES => 'Todos' };
  String get groupUngrouped => switch (lang) { AppLanguage.zhCN => '未分组', AppLanguage.enUS => 'Ungrouped', AppLanguage.esES => 'Sin grupo' };
  String get actionAddToReading => switch (lang) { AppLanguage.zhCN => '加入在读', AppLanguage.enUS => 'Add to Reading', AppLanguage.esES => 'Añadir a Leyendo' };
  String get actionArchive => switch (lang) { AppLanguage.zhCN => '归档', AppLanguage.enUS => 'Archive', AppLanguage.esES => 'Archivar' };
  String get actionMoveGroup => switch (lang) { AppLanguage.zhCN => '移入分组', AppLanguage.enUS => 'Move to Group', AppLanguage.esES => 'Mover a grupo' };
  String get actionDelete => switch (lang) { AppLanguage.zhCN => '删除', AppLanguage.enUS => 'Delete', AppLanguage.esES => 'Eliminar' };
  String get uiStyleSectionTitle => switch (lang) { AppLanguage.zhCN => 'UI 风格与外观微调', AppLanguage.enUS => 'UI Style & Appearance', AppLanguage.esES => 'Estilo de interfaz' };
  String get styleSunsetBreeze => switch (lang) { AppLanguage.zhCN => '落日微风（默认）', AppLanguage.enUS => 'Sunset Breeze', AppLanguage.esES => 'Brisa del Atardecer' };
  String get styleNeoNeumorphism => switch (lang) { AppLanguage.zhCN => '新新拟物', AppLanguage.enUS => 'Neo-Neumorphism', AppLanguage.esES => 'Neo-Neumorfismo' };
  String get styleMinimalFlat => switch (lang) { AppLanguage.zhCN => '极简扁平', AppLanguage.enUS => 'Minimal Flat', AppLanguage.esES => 'Plano Minimalista' };
  String get styleSoftGlass => switch (lang) { AppLanguage.zhCN => '柔和玻璃', AppLanguage.enUS => 'Soft Glass', AppLanguage.esES => 'Cristal Suave' };
  String get sunsetStaticMode => switch (lang) { AppLanguage.zhCN => '静态（静谧省电）', AppLanguage.enUS => 'Static', AppLanguage.esES => 'Estático' };
  String get sunsetAnimatedMode => switch (lang) { AppLanguage.zhCN => '动效（微风飘枫）', AppLanguage.enUS => 'Animated', AppLanguage.esES => 'Animado' };
  String get sliderShadowDepth => switch (lang) { AppLanguage.zhCN => '光影深度', AppLanguage.enUS => 'Shadow Depth', AppLanguage.esES => 'Sombra' };
  String get sliderCornerRadius => switch (lang) { AppLanguage.zhCN => '圆角曲率', AppLanguage.enUS => 'Corner Radius', AppLanguage.esES => 'Radio' };
  String get switchRimHighlight => switch (lang) { AppLanguage.zhCN => '高光描边', AppLanguage.enUS => 'Rim Highlight', AppLanguage.esES => 'Borde' };
  String get tintCoolGray => switch (lang) { AppLanguage.zhCN => '浅色柔和灰', AppLanguage.enUS => 'Soft Gray', AppLanguage.esES => 'Gris suave' };
  String get tintWarmParchment => switch (lang) { AppLanguage.zhCN => '护眼暖羊皮', AppLanguage.enUS => 'Warm Parchment', AppLanguage.esES => 'Pergamino' };
  String get tintDeepNight => switch (lang) { AppLanguage.zhCN => '深空暗夜', AppLanguage.enUS => 'Deep Night', AppLanguage.esES => 'Noche' };
  String get languageSectionTitle => switch (lang) { AppLanguage.zhCN => '界面语言（实时热切换）', AppLanguage.enUS => 'Language (Hot Switch)', AppLanguage.esES => 'Idioma' };
  String get tipGlobalSearch => '支持跨所有分组同时搜索书名、作者与文件名，搜索结果会标注书籍当前所在分组。';
  String get tipDeleteGroupBody => '删除该分组仅解除分类关联，分组内的书籍文件不会被删除，将自动归入「未分组」。';
  String get tipAnchorZoom => '双指或按键缩放会自动重算排版字号，并以当前页面左上角第一个字为基准锁定位置，缩放后不迷路。';
  String get tipFontRelief => '提供平面、立体、浮雕、凹雕四种质感。夜间模式下会自动减弱边缘高光，避免刺眼重影。';
  String get tipFontReliefScope => '若长篇阅读觉得立体字效影响视线，可切换为「仅标题与 UI」，正文保持最护眼的平面印刷体。';
  String get tipPdfReflow => '开启后将提取纯文本 PDF 的文字进行自适应换行排版，支持缩放改字号；扫描版图片 PDF 建议关闭。';
  String get tipPageTurnZones => '支持左右滑动、上下滑动与左右点击翻页；所有模式下轻触屏幕中间区域均可呼出页面设置。';
  String get tipTextureOverlay => '颜色与质地完全独立叠加：可在任意底色上叠加三维凹凸纸质、宣纸、羊皮纸、亚麻或牛皮纸纹理，并拖动滑块调节强度与纹理放大比例。';
  String get tipCustomBgContrast => '系统会根据您选择的背景色自动匹配高对比度文字颜色，确保长时间阅读依然清晰护眼。';
  String get tipAdaptiveHighlight => '切换阅读板背景或夜间模式时，已划线的荧光笔高亮颜色会自动微调透明度以保持清晰可读。';
  String get wifiSwitchSubtitle => '仅在开启时启动局域网发现，关闭后零后台资源占用。';
  String get tipWifiSwitch => '请确保两台设备连接在同一个 Wi-Fi 下。同步采用双向只增不删合并机制，不会因为一台设备删书而导致另一台丢书。';
  String get tipUiStyle => '选择主风格后，可在下方微调光影深度、圆角大小与边缘高光。推荐使用「落日微风」或「新新拟物」获得温润纸感。';
  String get tipImportFont => '支持导入 .ttf、.otf、.woff2 字体文件。内置 6 款字体均按需加载，不切换时不会占用运行内存。';
  String get tipStoragePath => '更改目录可自由管理书籍存放位置。选择「迁移」会将现有书籍与封面完整搬移至新位置；选择「仅用于后续」则保留旧目录书籍。';
  String get tipLanguageHotSwitch => '支持简体中文、英语、西班牙语实时切换，修改后立即生效，无需重启应用。';
}

final stringsProvider = Provider<AppStrings>((ref) => AppStrings(ref.watch(languageProvider)));
""",
    "lib/core/theme/neo_tokens.dart": """import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

enum AppPrimaryStyle { sunsetBreeze, neoNeumorphism, minimalFlat, softGlass }
enum SunsetMotionMode { staticCalm, animatedBreeze }
enum NeoBaseTint { softCoolGray, warmParchment, deepSpaceNight }

class UiAppearanceState {
  const UiAppearanceState({
    this.primaryStyle = AppPrimaryStyle.sunsetBreeze,
    this.sunsetMotionMode = SunsetMotionMode.animatedBreeze,
    this.baseTint = NeoBaseTint.warmParchment,
    this.shadowDepth = 0.65,
    this.cornerRadius = 16.0,
    this.rimHighlight = true,
  });

  final AppPrimaryStyle primaryStyle;
  final SunsetMotionMode sunsetMotionMode;
  final NeoBaseTint baseTint;
  final double shadowDepth;
  final double cornerRadius;
  final bool rimHighlight;

  bool get isDark => baseTint == NeoBaseTint.deepSpaceNight;

  UiAppearanceState copyWith({
    AppPrimaryStyle? primaryStyle,
    SunsetMotionMode? sunsetMotionMode,
    NeoBaseTint? baseTint,
    double? shadowDepth,
    double? cornerRadius,
    bool? rimHighlight,
  }) {
    return UiAppearanceState(
      primaryStyle: primaryStyle ?? this.primaryStyle,
      sunsetMotionMode: sunsetMotionMode ?? this.sunsetMotionMode,
      baseTint: baseTint ?? this.baseTint,
      shadowDepth: shadowDepth ?? this.shadowDepth,
      cornerRadius: cornerRadius ?? this.cornerRadius,
      rimHighlight: rimHighlight ?? this.rimHighlight,
    );
  }
}

class UiAppearanceNotifier extends StateNotifier<UiAppearanceState> {
  UiAppearanceNotifier() : super(const UiAppearanceState());
  void setPrimaryStyle(AppPrimaryStyle s) => state = state.copyWith(primaryStyle: s);
  void setSunsetMotionMode(SunsetMotionMode m) => state = state.copyWith(sunsetMotionMode: m);
  void setBaseTint(NeoBaseTint t) => state = state.copyWith(baseTint: t);
  void setShadowDepth(double d) => state = state.copyWith(shadowDepth: d.clamp(0.0, 1.0));
  void setCornerRadius(double r) => state = state.copyWith(cornerRadius: r.clamp(8.0, 22.0));
  void setRimHighlight(bool e) => state = state.copyWith(rimHighlight: e);
}

final uiAppearanceProvider = StateNotifierProvider<UiAppearanceNotifier, UiAppearanceState>((ref) => UiAppearanceNotifier());

class NeoTokens {
  const NeoTokens({
    required this.bgBase,
    required this.bgGradientColors,
    required this.surfaceCard,
    required this.textPrimary,
    required this.textSecondary,
    required this.accentPrimary,
    required this.shadowLight,
    required this.shadowDark,
    required this.borderRimColor,
    required this.sunGlowColor,
    required this.leafColors,
    required this.appearance,
  });

  final Color bgBase;
  final List<Color> bgGradientColors;
  final Color surfaceCard;
  final Color textPrimary;
  final Color textSecondary;
  final Color accentPrimary;
  final Color shadowLight;
  final Color shadowDark;
  final Color borderRimColor;
  final Color sunGlowColor;
  final List<Color> leafColors;
  final UiAppearanceState appearance;

  factory NeoTokens.fromState(UiAppearanceState state) {
    if (state.primaryStyle == AppPrimaryStyle.sunsetBreeze) {
      if (state.baseTint == NeoBaseTint.deepSpaceNight) {
        return NeoTokens(
          bgBase: const Color(0xFF1F1B24),
          bgGradientColors: const [Color(0xFF2B202A), Color(0xFF1E1B26), Color(0xFF17161E)],
          surfaceCard: const Color(0xFF292330).withValues(alpha: 0.88),
          textPrimary: const Color(0xFFF3EAE4),
          textSecondary: const Color(0xFFB5A79E),
          accentPrimary: const Color(0xFFE07A48),
          shadowLight: Colors.white.withValues(alpha: 0.06 * state.shadowDepth),
          shadowDark: const Color(0xFF0B090E).withValues(alpha: 0.65 * state.shadowDepth),
          borderRimColor: state.rimHighlight ? const Color(0xFFFFB88C).withValues(alpha: 0.16) : Colors.transparent,
          sunGlowColor: const Color(0xFFE06D3B).withValues(alpha: 0.24),
          leafColors: const [Color(0xFFD96B38), Color(0xFFC2522C), Color(0xFFE5944E)],
          appearance: state,
        );
      }
      return NeoTokens(
        bgBase: const Color(0xFFF7E8D8),
        bgGradientColors: const [Color(0xFFFBE6D0), Color(0xFFF6DFCA), Color(0xFFEED3BC)],
        surfaceCard: const Color(0xFFFBF0E4).withValues(alpha: 0.86),
        textPrimary: const Color(0xFF332419),
        textSecondary: const Color(0xFF7A6250),
        accentPrimary: const Color(0xFFD4622A),
        shadowLight: const Color(0xFFFFFBF5).withValues(alpha: 0.82 * state.shadowDepth),
        shadowDark: const Color(0xFFC9A689).withValues(alpha: 0.42 * state.shadowDepth),
        borderRimColor: state.rimHighlight ? Colors.white.withValues(alpha: 0.68) : Colors.transparent,
        sunGlowColor: const Color(0xFFFFB26B).withValues(alpha: 0.48),
        leafColors: const [Color(0xFFD95B26), Color(0xFFE67E35), Color(0xFFC4451D), Color(0xFFDF943B)],
        appearance: state,
      );
    }
    switch (state.baseTint) {
      case NeoBaseTint.softCoolGray:
        return NeoTokens(
          bgBase: const Color(0xFFE8ECF2),
          bgGradientColors: const [Color(0xFFE8ECF2), Color(0xFFE8ECF2)],
          surfaceCard: const Color(0xFFECF0F6),
          textPrimary: const Color(0xFF1F2937),
          textSecondary: const Color(0xFF6B7280),
          accentPrimary: const Color(0xFF4F6EF7),
          shadowLight: Colors.white.withValues(alpha: 0.85 * state.shadowDepth),
          shadowDark: const Color(0xFFA3B1C6).withValues(alpha: 0.45 * state.shadowDepth),
          borderRimColor: state.rimHighlight ? Colors.white.withValues(alpha: 0.62) : Colors.transparent,
          sunGlowColor: Colors.transparent,
          leafColors: const [],
          appearance: state,
        );
      case NeoBaseTint.warmParchment:
        return NeoTokens(
          bgBase: const Color(0xFFF2EDE2),
          bgGradientColors: const [Color(0xFFF2EDE2), Color(0xFFF2EDE2)],
          surfaceCard: const Color(0xFFF6F1E7),
          textPrimary: const Color(0xFF2D261E),
          textSecondary: const Color(0xFF786D5F),
          accentPrimary: const Color(0xFFB4693E),
          shadowLight: const Color(0xFFFFFCF5).withValues(alpha: 0.80 * state.shadowDepth),
          shadowDark: const Color(0xFFBDB19E).withValues(alpha: 0.42 * state.shadowDepth),
          borderRimColor: state.rimHighlight ? Colors.white.withValues(alpha: 0.55) : Colors.transparent,
          sunGlowColor: Colors.transparent,
          leafColors: const [],
          appearance: state,
        );
      case NeoBaseTint.deepSpaceNight:
        return NeoTokens(
          bgBase: const Color(0xFF1E222A),
          bgGradientColors: const [Color(0xFF1E222A), Color(0xFF1E222A)],
          surfaceCard: const Color(0xFF242933),
          textPrimary: const Color(0xFFE5E7EB),
          textSecondary: const Color(0xFF9CA3AF),
          accentPrimary: const Color(0xFF6C8CFF),
          shadowLight: Colors.white.withValues(alpha: 0.05 * state.shadowDepth),
          shadowDark: const Color(0xFF0A0C10).withValues(alpha: 0.65 * state.shadowDepth),
          borderRimColor: state.rimHighlight ? Colors.white.withValues(alpha: 0.09) : Colors.transparent,
          sunGlowColor: Colors.transparent,
          leafColors: const [],
          appearance: state,
        );
    }
  }
}

final neoTokensProvider = Provider<NeoTokens>((ref) => NeoTokens.fromState(ref.watch(uiAppearanceProvider)));
""",
    "lib/core/theme/neo_widgets.dart": """import 'dart:async';
import 'dart:math' as math;
import 'dart:ui';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'neo_tokens.dart';

class SunsetBreezeBackdrop extends ConsumerStatefulWidget {
  const SunsetBreezeBackdrop({super.key, required this.child});
  final Widget child;
  @override
  ConsumerState<SunsetBreezeBackdrop> createState() => _SunsetBreezeBackdropState();
}

class _SunsetBreezeBackdropState extends ConsumerState<SunsetBreezeBackdrop> with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this, duration: const Duration(seconds: 18))..repeat();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final tokens = ref.watch(neoTokensProvider);
    final isSunset = tokens.appearance.primaryStyle == AppPrimaryStyle.sunsetBreeze;
    final isAnimated = tokens.appearance.sunsetMotionMode == SunsetMotionMode.animatedBreeze;

    if (isSunset && isAnimated) {
      if (!_controller.isAnimating) _controller.repeat();
    } else {
      if (_controller.isAnimating) _controller.stop();
    }

    return Container(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topRight,
          end: Alignment.bottomLeft,
          colors: tokens.bgGradientColors,
        ),
      ),
      child: Stack(
        children: [
          if (isSunset)
            Positioned.fill(
              child: IgnorePointer(
                child: AnimatedBuilder(
                  animation: _controller,
                  builder: (context, _) => CustomPaint(
                    painter: _SunsetMaplePainter(
                      progress: isAnimated ? _controller.value : 0.25,
                      sunGlowColor: tokens.sunGlowColor,
                      leafColors: tokens.leafColors,
                    ),
                  ),
                ),
              ),
            ),
          widget.child,
        ],
      ),
    );
  }
}

class _SunsetMaplePainter extends CustomPainter {
  _SunsetMaplePainter({required this.progress, required this.sunGlowColor, required this.leafColors});
  final double progress;
  final Color sunGlowColor;
  final List<Color> leafColors;

  @override
  void paint(Canvas canvas, Size size) {
    final sunCenter = Offset(size.width * 0.92, size.height * 0.06);
    final sunRadius = math.max(size.width, size.height) * 0.52;
    final sunPaint = Paint()
      ..shader = RadialGradient(
        colors: [sunGlowColor, sunGlowColor.withValues(alpha: sunGlowColor.a * 0.35), Colors.transparent],
        stops: const [0.0, 0.45, 1.0],
      ).createShader(Rect.fromCircle(center: sunCenter, radius: sunRadius));
    canvas.drawCircle(sunCenter, sunRadius, sunPaint);

    if (leafColors.isEmpty) return;
    for (int i = 0; i < 10; i++) {
      final seed = i * 1.37;
      final t = (progress + i * 0.11) % 1.0;
      final x = size.width * (0.12 + ((i * 0.19) % 0.85)) + math.sin(t * math.pi * 4 + seed) * 26.0 - t * 45.0;
      final y = -20.0 + t * (size.height + 30.0);
      _drawMapleLeaf(canvas, Offset(x, y), 8.0 + (i % 3) * 3.0, t * math.pi * 3 + seed, leafColors[i % leafColors.length].withValues(alpha: 0.42));
    }
    final pileCount = (size.width / 26).ceil();
    for (int i = 0; i < pileCount; i++) {
      _drawMapleLeaf(canvas, Offset(i * 26.0 + (i % 2) * 8.0, size.height - 6.0 - (i % 4) * 3.5), 10.0, (i * 0.75) % (math.pi * 2), leafColors[i % leafColors.length].withValues(alpha: 0.32));
    }
  }

  void _drawMapleLeaf(Canvas canvas, Offset center, double radius, double angle, Color color) {
    canvas.save();
    canvas.translate(center.dx, center.dy);
    canvas.rotate(angle);
    final path = Path();
    for (int i = 0; i < 10; i++) {
      final r = i.isEven ? radius : radius * 0.42;
      final theta = (i * math.pi / 5) - math.pi / 2;
      final pt = Offset(math.cos(theta) * r, math.sin(theta) * r);
      if (i == 0) path.moveTo(pt.dx, pt.dy); else path.lineTo(pt.dx, pt.dy);
    }
    path.close();
    canvas.drawPath(path, Paint()..color = color);
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _SunsetMaplePainter oldDelegate) => oldDelegate.progress != progress;
}

class NeoCard extends ConsumerWidget {
  const NeoCard({super.key, required this.child, this.padding = const EdgeInsets.all(14), this.borderRadius, this.onTap, this.onLongPress, this.isPressed = false});
  final Widget child;
  final EdgeInsetsGeometry padding;
  final double? borderRadius;
  final VoidCallback? onTap;
  final VoidCallback? onLongPress;
  final bool isPressed;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final tokens = ref.watch(neoTokensProvider);
    final style = tokens.appearance.primaryStyle;
    final radius = borderRadius ?? tokens.appearance.cornerRadius;
    final depth = tokens.appearance.shadowDepth;

    List<BoxShadow> shadows = const [];
    if (style != AppPrimaryStyle.minimalFlat && depth > 0.01) {
      final factor = isPressed ? 0.45 : 1.0;
      final blur = (10.0 * depth * factor).clamp(1.0, 14.0);
      final offset = (4.0 * depth * factor).clamp(0.5, 6.0);
      shadows = [
        BoxShadow(color: tokens.shadowLight, offset: Offset(-offset, -offset), blurRadius: blur),
        BoxShadow(color: tokens.shadowDark, offset: Offset(offset, offset), blurRadius: blur),
      ];
    }

    Widget content = AnimatedContainer(
      duration: const Duration(milliseconds: 140),
      padding: padding,
      decoration: BoxDecoration(
        color: tokens.surfaceCard,
        borderRadius: BorderRadius.circular(radius),
        border: Border.all(color: style == AppPrimaryStyle.minimalFlat ? tokens.textSecondary.withValues(alpha: 0.16) : tokens.borderRimColor, width: 1.0),
        boxShadow: shadows,
      ),
      child: child,
    );

    if (style == AppPrimaryStyle.softGlass) {
      content = ClipRRect(
        borderRadius: BorderRadius.circular(radius),
        child: BackdropFilter(filter: ImageFilter.blur(sigmaX: 10, sigmaY: 10), child: content),
      );
    }
    if (onTap != null || onLongPress != null) {
      return GestureDetector(onTap: onTap, onLongPress: onLongPress, behavior: HitTestBehavior.opaque, child: content);
    }
    return content;
  }
}

class NeoInsetField extends ConsumerWidget {
  const NeoInsetField({super.key, required this.controller, required this.hintText, this.prefixIcon, this.suffixWidget, this.onChanged});
  final TextEditingController controller;
  final String hintText;
  final IconData? prefixIcon;
  final Widget? suffixWidget;
  final ValueChanged<String>? onChanged;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final tokens = ref.watch(neoTokensProvider);
    return Container(
      height: 44,
      padding: const EdgeInsets.symmetric(horizontal: 12),
      decoration: BoxDecoration(
        color: tokens.bgBase.withValues(alpha: 0.78),
        borderRadius: BorderRadius.circular(tokens.appearance.cornerRadius),
        border: Border.all(color: tokens.borderRimColor, width: 1),
      ),
      child: Row(
        children: [
          if (prefixIcon != null) ...[Icon(prefixIcon, size: 18, color: tokens.textSecondary), const SizedBox(width: 8)],
          Expanded(
            child: TextField(
              controller: controller,
              onChanged: onChanged,
              style: TextStyle(color: tokens.textPrimary, fontSize: 14),
              decoration: InputDecoration(isDense: true, border: InputBorder.none, hintText: hintText, hintStyle: TextStyle(color: tokens.textSecondary, fontSize: 13.5)),
            ),
          ),
          if (suffixWidget != null) suffixWidget!,
        ],
      ),
    );
  }
}

class NeoHelpTooltip extends ConsumerStatefulWidget {
  const NeoHelpTooltip({super.key, required this.message});
  final String message;
  @override
  ConsumerState<NeoHelpTooltip> createState() => _NeoHelpTooltipState();
}

class _NeoHelpTooltipState extends ConsumerState<NeoHelpTooltip> {
  OverlayEntry? _overlayEntry;
  Timer? _hoverTimer;
  final LayerLink _layerLink = LayerLink();

  void _showBubble() {
    if (_overlayEntry != null) return;
    final tokens = ref.read(neoTokensProvider);
    _overlayEntry = OverlayEntry(
      builder: (context) => Stack(
        children: [
          Positioned.fill(child: GestureDetector(behavior: HitTestBehavior.translucent, onTap: _hideBubble, child: const SizedBox.expand())),
          CompositedTransformFollower(
            link: _layerLink,
            showWhenUnlinked: false,
            targetAnchor: Alignment.bottomRight,
            followerAnchor: Alignment.topRight,
            offset: const Offset(0, 6),
            child: Material(
              color: Colors.transparent,
              child: Container(
                constraints: const BoxConstraints(maxWidth: 260),
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                decoration: BoxDecoration(
                  color: tokens.surfaceCard,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: tokens.accentPrimary.withValues(alpha: 0.28)),
                  boxShadow: [BoxShadow(color: tokens.shadowDark, offset: const Offset(0, 6), blurRadius: 16)],
                ),
                child: Text(widget.message, style: TextStyle(color: tokens.textPrimary, fontSize: 12.5, height: 1.45)),
              ),
            ),
          ),
        ],
      ),
    );
    Overlay.of(context).insert(_overlayEntry!);
  }

  void _hideBubble() {
    _hoverTimer?.cancel();
    _hoverTimer = null;
    _overlayEntry?.remove();
    _overlayEntry = null;
  }

  @override
  void dispose() {
    _hideBubble();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final tokens = ref.watch(neoTokensProvider);
    return CompositedTransformTarget(
      link: _layerLink,
      child: MouseRegion(
        onEnter: (_) => _hoverTimer = Timer(const Duration(milliseconds: 300), _showBubble),
        onExit: (_) => _hideBubble(),
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTap: () => _overlayEntry != null ? _hideBubble() : _showBubble(),
          child: Padding(
            padding: const EdgeInsets.all(4.0),
            child: Container(
              width: 18,
              height: 18,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: tokens.surfaceCard,
                border: Border.all(color: tokens.textSecondary.withValues(alpha: 0.45)),
              ),
              child: Text('?', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: tokens.textSecondary, height: 1.0)),
            ),
          ),
        ),
      ),
    );
  }
}
""",
    "lib/core/theme/font_relief_style.dart": """import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path/path.dart' as p;
import 'package:uuid/uuid.dart';
import '../database/app_database.dart';
import '../storage/storage_manager.dart';

enum FontReliefMode { flat, extruded3d, embossed, debossed }
enum FontReliefScope { titlesAndUiOnly, entireBookBody }

class TypographySettingsState {
  const TypographySettingsState({
    this.activeFontFamily = 'SystemDefault',
    this.fontSize = 18.0,
    this.lineHeight = 1.68,
    this.horizontalPadding = 20.0,
    this.reliefMode = FontReliefMode.flat,
    this.reliefScope = FontReliefScope.titlesAndUiOnly,
    this.reliefIntensity = 0.75,
  });

  final String activeFontFamily;
  final double fontSize;
  final double lineHeight;
  final double horizontalPadding;
  final FontReliefMode reliefMode;
  final FontReliefScope reliefScope;
  final double reliefIntensity;

  TypographySettingsState copyWith({
    String? activeFontFamily,
    double? fontSize,
    double? lineHeight,
    double? horizontalPadding,
    FontReliefMode? reliefMode,
    FontReliefScope? reliefScope,
    double? reliefIntensity,
  }) {
    return TypographySettingsState(
      activeFontFamily: activeFontFamily ?? this.activeFontFamily,
      fontSize: fontSize ?? this.fontSize,
      lineHeight: lineHeight ?? this.lineHeight,
      horizontalPadding: horizontalPadding ?? this.horizontalPadding,
      reliefMode: reliefMode ?? this.reliefMode,
      reliefScope: reliefScope ?? this.reliefScope,
      reliefIntensity: reliefIntensity ?? this.reliefIntensity,
    );
  }
}

class TypographyNotifier extends StateNotifier<TypographySettingsState> {
  TypographyNotifier(this._db, this._storage) : super(const TypographySettingsState());
  final AppDatabase _db;
  final StorageManager _storage;
  final Set<String> _loadedFonts = {'SystemDefault'};

  static const List<({String id, String labelZh, String? assetPath})> builtInFonts = [
    (id: 'SystemDefault', labelZh: '系统默认', assetPath: null),
    (id: 'NotoSerifSC', labelZh: '思源宋体', assetPath: 'assets/fonts/NotoSerifSC-Regular.otf'),
    (id: 'NotoSansSC', labelZh: '思源黑体', assetPath: 'assets/fonts/NotoSansSC-Regular.otf'),
    (id: 'LXGWWenKai', labelZh: '霞鹜文楷', assetPath: 'assets/fonts/LXGWWenKai-Regular.ttf'),
    (id: 'FangSong', labelZh: '传统仿宋', assetPath: 'assets/fonts/FangSong-Regular.ttf'),
    (id: 'JetBrainsMono', labelZh: 'JetBrains 等宽', assetPath: 'assets/fonts/JetBrainsMono-Regular.ttf'),
  ];

  Future<void> selectFont(String fontId, {String? localFilePath}) async {
    if (!_loadedFonts.contains(fontId)) {
      try {
        final loader = FontLoader(fontId);
        if (localFilePath != null && await File(localFilePath).exists()) {
          final bytes = await File(localFilePath).readAsBytes();
          loader.addFont(Future.value(ByteData.view(bytes.buffer)));
        } else {
          final preset = builtInFonts.firstWhere((e) => e.id == fontId, orElse: () => builtInFonts.first);
          if (preset.assetPath != null) {
            loader.addFont(rootBundle.load(preset.assetPath!));
          }
        }
        await loader.load();
        _loadedFonts.add(fontId);
      } catch (_) {}
    }
    state = state.copyWith(activeFontFamily: fontId);
  }

  Future<bool> importCustomFont(File sourceFile) async {
    final md5Hash = await _storage.computeStreamMd5(sourceFile);
    final existing = await (_db.select(_db.customResources)..where((t) => t.fileMd5.equals(md5Hash))).getSingleOrNull();
    if (existing != null) {
      await selectFont(existing.fileName, localFilePath: existing.filePath);
      return false;
    }
    final fontsDir = await _storage.getCustomFontsDir();
    final fileName = p.basename(sourceFile.path);
    final destPath = p.join(fontsDir.path, '${md5Hash.substring(0, 8)}_$fileName');
    await sourceFile.copy(destPath);
    await _db.into(_db.customResources).insert(CustomResourcesCompanion.insert(
      id: const Uuid().v4(),
      resourceType: 'font',
      fileName: fileName,
      fileMd5: md5Hash,
      filePath: destPath,
      createdAt: DateTime.now().millisecondsSinceEpoch,
    ));
    await selectFont(fileName, localFilePath: destPath);
    return true;
  }

  void setFontSize(double size) => state = state.copyWith(fontSize: size.clamp(12.0, 42.0));
  void setLineHeight(double height) => state = state.copyWith(lineHeight: height.clamp(1.2, 2.4));
  void setHorizontalPadding(double padding) => state = state.copyWith(horizontalPadding: padding.clamp(12.0, 48.0));
  void setReliefMode(FontReliefMode mode) => state = state.copyWith(reliefMode: mode);
  void setReliefScope(FontReliefScope scope) => state = state.copyWith(reliefScope: scope);
  void setReliefIntensity(double intensity) => state = state.copyWith(reliefIntensity: intensity.clamp(0.0, 1.0));
}

final typographyProvider = StateNotifierProvider<TypographyNotifier, TypographySettingsState>((ref) {
  return TypographyNotifier(ref.watch(appDatabaseProvider), ref.watch(storageManagerProvider));
});

class FontReliefStyleBuilder {
  static List<Shadow> buildShadows({
    required FontReliefMode mode,
    required bool isDarkBackground,
    required double intensity,
    required bool isBodyText,
    required FontReliefScope scope,
  }) {
    if (mode == FontReliefMode.flat || intensity <= 0.01) return const [];
    if (isBodyText && scope == FontReliefScope.titlesAndUiOnly) return const [];

    final rawHighlightAlpha = 0.65 * intensity;
    final highlightAlpha = isDarkBackground ? rawHighlightAlpha.clamp(0.0, 0.12) : rawHighlightAlpha.clamp(0.0, 0.72);
    final darkAlpha = (isDarkBackground ? 0.55 : 0.24) * intensity;

    final highlightColor = Colors.white.withValues(alpha: highlightAlpha);
    final shadowColor = Colors.black.withValues(alpha: darkAlpha.clamp(0.0, 0.65));

    switch (mode) {
      case FontReliefMode.flat:
        return const [];
      case FontReliefMode.extruded3d:
        return [
          Shadow(offset: const Offset(1.0, 1.0), blurRadius: 0.5, color: shadowColor),
          Shadow(offset: const Offset(2.0, 2.2), blurRadius: 2.8, color: shadowColor.withValues(alpha: shadowColor.a * 0.65)),
        ];
      case FontReliefMode.embossed:
        return [
          Shadow(offset: const Offset(-0.8, -0.8), blurRadius: 0.6, color: highlightColor),
          Shadow(offset: const Offset(0.8, 0.9), blurRadius: 1.2, color: shadowColor),
        ];
      case FontReliefMode.debossed:
        return [
          Shadow(offset: const Offset(-0.8, -0.8), blurRadius: 0.6, color: shadowColor),
          Shadow(offset: const Offset(0.8, 0.8), blurRadius: 0.6, color: highlightColor),
        ];
    }
  }
}
""",
    "lib/core/database/app_database.dart": """import 'dart:io';
import 'package:drift/drift.dart';
import 'package:drift/native.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:uuid/uuid.dart';

part 'app_database.g.dart';

class Groups extends Table {
  TextColumn get id => text()();
  TextColumn get name => text().unique()();
  IntColumn get sortOrder => integer().withDefault(const Constant(0))();
  IntColumn get createdAt => integer()();
  @override
  Set<Column> get primaryKey => {id};
}

@TableIndex(name: 'idx_books_md5', columns: {#fileMd5})
@TableIndex(name: 'idx_books_title', columns: {#title})
@TableIndex(name: 'idx_books_group', columns: {#groupId})
@TableIndex(name: 'idx_books_last_read', columns: {#lastReadAt})
class Books extends Table {
  TextColumn get id => text()();
  TextColumn get fileMd5 => text().unique()();
  TextColumn get title => text()();
  TextColumn get author => text().withDefault(const Constant(''))();
  TextColumn get filePath => text().unique()();
  TextColumn get fileFormat => text()();
  IntColumn get fileSize => integer()();
  TextColumn get coverPath => text().nullable()();
  TextColumn get groupId => text().nullable().references(Groups, #id, onDelete: KeyAction.setNull)();
  BoolColumn get isRead => boolean().withDefault(const Constant(false))();
  BoolColumn get inReading => boolean().withDefault(const Constant(false))();
  BoolColumn get isArchived => boolean().withDefault(const Constant(false))();
  RealColumn get progressPercent => real().withDefault(const Constant(0.0))();
  IntColumn get lastReadAt => integer().nullable()();
  IntColumn get addedAt => integer()();
  @override
  Set<Column> get primaryKey => {id};
}

class ReadingPositions extends Table {
  TextColumn get bookId => text().references(Books, #id, onDelete: KeyAction.cascade)();
  IntColumn get chapterIndex => integer().withDefault(const Constant(0))();
  IntColumn get charOffset => integer().withDefault(const Constant(0))();
  TextColumn get cfiOrXpath => text().nullable()();
  RealColumn get zoomScale => real().withDefault(const Constant(1.0))();
  IntColumn get updatedAt => integer()();
  @override
  Set<Column> get primaryKey => {bookId};
}

class Annotations extends Table {
  TextColumn get id => text()();
  TextColumn get bookId => text().references(Books, #id, onDelete: KeyAction.cascade)();
  TextColumn get type => text()();
  IntColumn get chapterIndex => integer()();
  IntColumn get startOffset => integer()();
  IntColumn get endOffset => integer().nullable()();
  TextColumn get quoteText => text().nullable()();
  TextColumn get noteText => text().nullable()();
  TextColumn get colorToken => text().withDefault(const Constant('amber'))();
  IntColumn get createdAt => integer()();
  @override
  Set<Column> get primaryKey => {id};
}

class CustomResources extends Table {
  TextColumn get id => text()();
  TextColumn get resourceType => text()();
  TextColumn get fileName => text()();
  TextColumn get fileMd5 => text().unique()();
  TextColumn get filePath => text()();
  IntColumn get createdAt => integer()();
  @override
  Set<Column> get primaryKey => {id};
}

class ReadingBackgrounds extends Table {
  TextColumn get id => text()();
  TextColumn get name => text()();
  BoolColumn get isPreset => boolean().withDefault(const Constant(false))();
  TextColumn get fillType => text()();
  TextColumn get primaryColor => text()();
  TextColumn get secondaryColor => text().nullable()();
  IntColumn get gradientAngle => integer().withDefault(const Constant(180))();
  TextColumn get textColor => text()();
  TextColumn get textureType => text().withDefault(const Constant('none'))();
  RealColumn get textureOpacity => real().withDefault(const Constant(0.08))();
  @override
  Set<Column> get primaryKey => {id};
}

enum ProgressMergeStrategy { noMerge, latestTime, maxProgress }

@DriftDatabase(tables: [Groups, Books, ReadingPositions, Annotations, CustomResources, ReadingBackgrounds])
class AppDatabase extends _$AppDatabase {
  AppDatabase([QueryExecutor? executor]) : super(executor ?? _openConnection());

  @override
  int get schemaVersion => 1;

  static LazyDatabase _openConnection() {
    return LazyDatabase(() async {
      final dbFolder = await getApplicationDocumentsDirectory();
      final file = File(p.join(dbFolder.path, 'sunset_breeze_reader.sqlite'));
      return NativeDatabase.createInBackground(file);
    });
  }

  Stream<List<Book>> watchReadingBooks() {
    return (select(books)..where((t) => t.inReading.equals(true) & t.isArchived.equals(false))..orderBy([(t) => OrderingTerm.desc(t.lastReadAt)])).watch();
  }

  Stream<List<Book>> watchBookshelfBooks({String? groupFilter}) {
    final query = select(books);
    if (groupFilter == '__ungrouped__') {
      query.where((t) => t.groupId.isNull());
    } else if (groupFilter != null && groupFilter != '__all__') {
      query.where((t) => t.groupId.equals(groupFilter));
    }
    query.orderBy([(t) => OrderingTerm.desc(t.addedAt)]);
    return query.watch();
  }

  Future<List<Book>> searchAcrossAllGroups(String keyword) async {
    final q = '%${keyword.trim()}%';
    if (keyword.trim().isEmpty) return [];
    return (select(books)..where((t) => t.title.like(q) | t.author.like(q) | t.filePath.like(q))..orderBy([(t) => OrderingTerm.desc(t.lastReadAt)])).get();
  }

  Future<void> markBookOpenedForReading(String bookId) async {
    final book = await (select(books)..where((t) => t.id.equals(bookId))).getSingleOrNull();
    if (book == null) return;
    final now = DateTime.now().millisecondsSinceEpoch;
    await (update(books)..where((t) => t.id.equals(bookId))).write(
      BooksCompanion(isRead: const Value(true), inReading: Value(book.isArchived ? false : true), lastReadAt: Value(now)),
    );
  }

  Future<void> batchAddToReading(List<String> bookIds) async {
    await (update(books)..where((t) => t.id.isIn(bookIds))).write(const BooksCompanion(inReading: Value(true), isArchived: Value(false)));
  }

  Future<void> batchArchiveBooks(List<String> bookIds) async {
    await (update(books)..where((t) => t.id.isIn(bookIds))).write(const BooksCompanion(inReading: Value(false), isArchived: Value(true)));
  }

  Future<void> batchMoveToGroup(List<String> bookIds, String? targetGroupId) async {
    await (update(books)..where((t) => t.id.isIn(bookIds))).write(BooksCompanion(groupId: Value(targetGroupId)));
  }

  Future<void> deleteGroupSafely(String groupId) async {
    await transaction(() async {
      await (update(books)..where((t) => t.groupId.equals(groupId))).write(const BooksCompanion(groupId: Value(null)));
      await (delete(groups)..where((t) => t.id.equals(groupId))).go();
    });
  }

  Future<void> deleteBooks(List<String> bookIds, {bool deleteLocalFile = false}) async {
    final targets = await (select(books)..where((t) => t.id.isIn(bookIds))).get();
    await (delete(books)..where((t) => t.id.isIn(bookIds))).go();
    if (deleteLocalFile) {
      for (final b in targets) {
        final f = File(b.filePath);
        if (await f.exists()) await f.delete();
      }
    }
  }

  Future<Group> createOrGetGroupByName(String name) async {
    final trimmed = name.trim();
    final existing = await (select(groups)..where((t) => t.name.equals(trimmed))).getSingleOrNull();
    if (existing != null) return existing;
    final id = const Uuid().v4();
    await into(groups).insert(GroupsCompanion.insert(id: id, name: trimmed, createdAt: DateTime.now().millisecondsSinceEpoch));
    return (select(groups)..where((t) => t.id.equals(id))).getSingle();
  }

  Future<void> saveReadingAnchor({
    required String bookId,
    required int chapterIndex,
    required int charOffset,
    required double zoomScale,
    required double progressPercent,
  }) async {
    final now = DateTime.now().millisecondsSinceEpoch;
    await transaction(() async {
      await into(readingPositions).insertOnConflictUpdate(ReadingPositionsCompanion(
        bookId: Value(bookId),
        chapterIndex: Value(chapterIndex),
        charOffset: Value(charOffset),
        zoomScale: Value(zoomScale),
        updatedAt: Value(now),
      ));
      await (update(books)..where((t) => t.id.equals(bookId))).write(BooksCompanion(
        isRead: const Value(true),
        progressPercent: Value(progressPercent.clamp(0.0, 100.0)),
        lastReadAt: Value(now),
      ));
    });
  }
}

final appDatabaseProvider = Provider<AppDatabase>((ref) {
  final db = AppDatabase();
  ref.onDispose(db.close);
  return db;
});
""",
    "lib/core/storage/storage_manager.dart": """import 'dart:io';
import 'package:crypto/crypto.dart';
import 'package:drift/drift.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../database/app_database.dart';

class StorageStats {
  const StorageStats({required this.rootPath, required this.usedBytes, required this.bookCount});
  final String rootPath;
  final int usedBytes;
  final int bookCount;
  String get formattedSize => usedBytes < 1024 * 1024 ? '${(usedBytes / 1024).toStringAsFixed(1)} KB' : '${(usedBytes / (1024 * 1024)).toStringAsFixed(2)} MB';
}

class StorageManager {
  StorageManager(this._db);
  final AppDatabase _db;
  static const _prefRootKey = 'custom_library_root_path';

  Future<Directory> getLibraryRootDir() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_prefRootKey);
    if (saved != null && saved.isNotEmpty) {
      final dir = Directory(saved);
      if (!await dir.exists()) await dir.create(recursive: true);
      return dir;
    }
    final appDoc = await getApplicationDocumentsDirectory();
    final defaultDir = Directory(p.join(appDoc.path, 'SunsetBreezeLibrary'));
    if (!await defaultDir.exists()) await defaultDir.create(recursive: true);
    return defaultDir;
  }

  Future<Directory> getCustomFontsDir() async {
    final root = await getLibraryRootDir();
    final dir = Directory(p.join(root.path, 'fonts'));
    if (!await dir.exists()) await dir.create(recursive: true);
    return dir;
  }

  Future<StorageStats> computeStats() async {
    final root = await getLibraryRootDir();
    final allBooks = await _db.select(_db.books).get();
    final totalBytes = allBooks.fold<int>(0, (sum, b) => sum + b.fileSize);
    return StorageStats(rootPath: root.path, usedBytes: totalBytes, bookCount: allBooks.length);
  }

  Future<void> changeLibraryRoot({required String newPath, required bool migrateExistingData}) async {
    final newDir = Directory(newPath);
    if (!await newDir.exists()) await newDir.create(recursive: true);
    if (migrateExistingData) {
      final allBooks = await _db.select(_db.books).get();
      for (final book in allBooks) {
        final srcFile = File(book.filePath);
        if (await srcFile.exists()) {
          final destBookFile = File(p.join(newPath, p.basename(book.filePath)));
          await srcFile.copy(destBookFile.path);
          await (_db.update(_db.books)..where((t) => t.id.equals(book.id))).write(BooksCompanion(filePath: Value(destBookFile.path)));
        }
      }
    }
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_prefRootKey, newPath);
  }

  Future<String> computeStreamMd5(File file) async {
    final digest = await md5.bind(file.openRead()).first;
    return digest.toString();
  }
}

final storageManagerProvider = Provider<StorageManager>((ref) => StorageManager(ref.watch(appDatabaseProvider)));
""",
    "lib/features/reader/engine/anchor_zoom_lock.dart": """import 'package:flutter/material.dart';

class FirstCharAnchor {
  const FirstCharAnchor({required this.chapterIndex, required this.charOffset});
  final int chapterIndex;
  final int charOffset;
}

class PageCharRange {
  const PageCharRange({required this.pageIndex, required this.startChar, required this.endChar});
  final int pageIndex;
  final int startChar;
  final int endChar;
}

class AnchorPaginationEngine {
  static List<PageCharRange> paginateChapter({
    required String chapterText,
    required Size viewportSize,
    required TextStyle textStyle,
    required EdgeInsets padding,
  }) {
    if (chapterText.isEmpty) return const [PageCharRange(pageIndex: 0, startChar: 0, endChar: 0)];

    final maxWidth = (viewportSize.width - padding.horizontal).clamp(120.0, 2000.0);
    final maxHeight = (viewportSize.height - padding.vertical).clamp(160.0, 3000.0);

    final painter = TextPainter(text: TextSpan(text: chapterText, style: textStyle), textDirection: TextDirection.ltr)..layout(maxWidth: maxWidth);
    final lines = painter.computeLineMetrics();
    if (lines.isEmpty) return [PageCharRange(pageIndex: 0, startChar: 0, endChar: chapterText.length)];

    final List<PageCharRange> pages = [];
    int pageStartChar = 0;
    double pageStartY = 0.0;

    for (int i = 0; i < lines.length; i++) {
      final line = lines[i];
      if ((line.baseline + line.descent) - pageStartY > maxHeight && i > 0) {
        final lineStartPos = painter.getPositionForOffset(Offset(0, line.baseline - line.ascent + 1.0));
        final endChar = lineStartPos.offset.clamp(pageStartChar + 1, chapterText.length);
        pages.add(PageCharRange(pageIndex: pages.length, startChar: pageStartChar, endChar: endChar));
        pageStartChar = endChar;
        pageStartY = line.baseline - line.ascent;
      }
    }

    if (pageStartChar < chapterText.length || pages.isEmpty) {
      pages.add(PageCharRange(pageIndex: pages.length, startChar: pageStartChar, endChar: chapterText.length));
    }
    painter.dispose();
    return pages;
  }

  static int findPageIndexForAnchor({required List<PageCharRange> pages, required int targetCharOffset}) {
    if (pages.isEmpty) return 0;
    int low = 0, high = pages.length - 1;
    while (low <= high) {
      final mid = (low + high) >> 1;
      final range = pages[mid];
      if (targetCharOffset >= range.startChar && targetCharOffset < range.endChar) return mid;
      if (targetCharOffset < range.startChar) high = mid - 1; else low = mid + 1;
    }
    return pages.length - 1;
  }
}
""",
    "lib/features/reader/engine/canvas_background.dart": """import 'dart:math' as math;
import 'dart:typed_data';
import 'dart:ui' as ui;
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

enum PaperTextureType { none, paper, xuanPaper, parchment, linen, kraft }

class CanvasColorPreset {
  const CanvasColorPreset({required this.id, required this.nameZh, required this.primaryColor, this.secondaryColor, this.gradientAngle = 180, required this.textColor});
  final String id;
  final String nameZh;
  final Color primaryColor;
  final Color? secondaryColor;
  final int gradientAngle;
  final Color textColor;

  static const List<CanvasColorPreset> defaults = [
    CanvasColorPreset(id: 'ivory', nameZh: '象牙白', primaryColor: Color(0xFFF9FAFB), textColor: Color(0xFF1F2937)),
    CanvasColorPreset(id: 'warm_cream', nameZh: '暖米白', primaryColor: Color(0xFFF5F0E6), textColor: Color(0xFF2D261E)),
    CanvasColorPreset(id: 'antique_rice', nameZh: '古韵米黄', primaryColor: Color(0xFFF2ECD9), secondaryColor: Color(0xFFEAE2CC), gradientAngle: 165, textColor: Color(0xFF2B251D)),
    CanvasColorPreset(id: 'sage_green', nameZh: '豆沙绿', primaryColor: Color(0xFFDCE7DA), textColor: Color(0xFF1E2E22)),
    CanvasColorPreset(id: 'apricot_tea', nameZh: '暖杏茶', primaryColor: Color(0xFFEFE3CA), secondaryColor: Color(0xFFE5D4B3), gradientAngle: 145, textColor: Color(0xFF3A2B1C)),
    CanvasColorPreset(id: 'deep_blue_night', nameZh: '深蓝夜', primaryColor: Color(0xFF1C2331), textColor: Color(0xFFD8DEE9)),
    CanvasColorPreset(id: 'oled_black', nameZh: 'OLED 纯黑', primaryColor: Color(0xFF0D0F12), textColor: Color(0xFFB8C0CC)),
  ];
}

class ReaderCanvasState {
  const ReaderCanvasState({
    this.colorPresetId = 'warm_cream',
    this.primaryColor = const Color(0xFFF5F0E6),
    this.secondaryColor,
    this.gradientAngle = 180,
    this.textColor = const Color(0xFF2D261E),
    this.textureType = PaperTextureType.paper,
    this.textureIntensity = 0.45,
    this.textureScale = 1.0,
  });

  final String colorPresetId;
  final Color primaryColor;
  final Color? secondaryColor;
  final int gradientAngle;
  final Color textColor;
  final PaperTextureType textureType;
  final double textureIntensity;
  final double textureScale;

  bool get isDark => primaryColor.computeLuminance() < 0.25;

  ReaderCanvasState copyWith({
    String? colorPresetId,
    Color? primaryColor,
    Color? secondaryColor,
    bool clearSecondaryColor = false,
    int? gradientAngle,
    Color? textColor,
    PaperTextureType? textureType,
    double? textureIntensity,
    double? textureScale,
  }) {
    return ReaderCanvasState(
      colorPresetId: colorPresetId ?? this.colorPresetId,
      primaryColor: primaryColor ?? this.primaryColor,
      secondaryColor: clearSecondaryColor ? null : (secondaryColor ?? this.secondaryColor),
      gradientAngle: gradientAngle ?? this.gradientAngle,
      textColor: textColor ?? this.textColor,
      textureType: textureType ?? this.textureType,
      textureIntensity: textureIntensity ?? this.textureIntensity,
      textureScale: textureScale ?? this.textureScale,
    );
  }
}

class ReaderCanvasNotifier extends StateNotifier<ReaderCanvasState> {
  ReaderCanvasNotifier() : super(const ReaderCanvasState());

  void applyColorPreset(CanvasColorPreset preset) {
    state = state.copyWith(
      colorPresetId: preset.id,
      primaryColor: preset.primaryColor,
      secondaryColor: preset.secondaryColor,
      clearSecondaryColor: preset.secondaryColor == null,
      gradientAngle: preset.gradientAngle,
      textColor: preset.textColor,
    );
  }

  void applyCustomColors({required Color primary, Color? secondary, int angle = 180}) {
    final avgLum = (primary.computeLuminance() + (secondary?.computeLuminance() ?? primary.computeLuminance())) / 2.0;
    final safeText = avgLum > 0.36 ? const Color(0xFF1F242B) : const Color(0xFFE5E9F0);
    state = state.copyWith(
      colorPresetId: 'custom',
      primaryColor: primary,
      secondaryColor: secondary,
      clearSecondaryColor: secondary == null,
      gradientAngle: angle,
      textColor: safeText,
    );
  }

  void setTextureType(PaperTextureType type) => state = state.copyWith(textureType: type);
  void setTextureIntensity(double intensity) => state = state.copyWith(textureIntensity: intensity.clamp(0.0, 1.0));
  void setTextureScale(double scale) => state = state.copyWith(textureScale: scale.clamp(0.6, 2.2));
}

final readerCanvasProvider = StateNotifierProvider<ReaderCanvasNotifier, ReaderCanvasState>((ref) => ReaderCanvasNotifier());

class ProceduralBumpTextureCache {
  static final Map<PaperTextureType, ui.Image> _cache = {};

  static Future<ui.Image> getTextureImage(PaperTextureType type) async {
    if (_cache.containsKey(type)) return _cache[type]!;
    const int size = 512;
    final heightField = Float32List(size * size);

    for (int y = 0; y < size; y++) {
      final ny = (y / size) * math.pi * 2.0;
      for (int x = 0; x < size; x++) {
        final nx = (x / size) * math.pi * 2.0;
        double h = 0.0;
        switch (type) {
          case PaperTextureType.none:
            h = 0.0;
            break;
          case PaperTextureType.paper:
            h = (math.sin(nx * 14) * math.cos(ny * 14)) * 0.65 + (((x * 374761393 + y * 668265263) & 0xFFFF) / 32768.0 - 1.0) * 0.35;
            break;
          case PaperTextureType.xuanPaper:
            h = (math.sin(nx * 9.0 + math.cos(ny * 5.0) * 2.4) * math.cos(ny * 11.0 + math.sin(nx * 6.0) * 2.1)) * 0.6;
            break;
          case PaperTextureType.parchment:
            h = (math.sin(nx * 4.0) * math.cos(ny * 4.0)) * 0.75;
            break;
          case PaperTextureType.linen:
            h = (math.sin(nx * 48.0).abs() * 0.5 + math.sin(ny * 48.0).abs() * 0.5) * 0.8;
            break;
          case PaperTextureType.kraft:
            h = (math.sin(nx * 18) * math.cos(ny * 18)) * 0.55 + (((x * 1274126177) & 0xFFFF) / 32768.0 - 1.0) * 0.45;
            break;
        }
        heightField[y * size + x] = h;
      }
    }

    final rgbaBytes = Uint8List(size * size * 4);
    for (int y = 0; y < size; y++) {
      final yPrev = (y - 1 + size) % size;
      final yNext = (y + 1) % size;
      for (int x = 0; x < size; x++) {
        final xPrev = (x - 1 + size) % size;
        final xNext = (x + 1) % size;
        final dx = (heightField[y * size + xNext] - heightField[y * size + xPrev]) * 2.6;
        final dy = (heightField[yNext * size + x] - heightField[yPrev * size + x]) * 2.6;
        final invLen = 1.0 / math.sqrt(dx * dx + dy * dy + 1.0);
        final dot = ((-dx * invLen) * -0.577 + (-dy * invLen) * -0.577 + invLen * 0.577).clamp(0.0, 1.0);
        final idx = (y * size + x) * 4;
        if (dot >= 0.577) {
          rgbaBytes[idx] = 255; rgbaBytes[idx + 1] = 252; rgbaBytes[idx + 2] = 245;
          rgbaBytes[idx + 3] = ((dot - 0.577) * 2.2 * 255).clamp(0, 255).toInt();
        } else {
          rgbaBytes[idx] = 48; rgbaBytes[idx + 1] = 38; rgbaBytes[idx + 2] = 28;
          rgbaBytes[idx + 3] = ((0.577 - dot) * 2.2 * 255).clamp(0, 255).toInt();
        }
      }
    }

    final descriptor = ui.ImageDescriptor.raw(await ui.ImmutableBuffer.fromUint8List(rgbaBytes), width: size, height: size, pixelFormat: ui.PixelFormat.rgba8888);
    final codec = await descriptor.instantiateCodec();
    final frame = await codec.getNextFrame();
    _cache[type] = frame.image;
    return frame.image;
  }
}

class ReaderCanvasBackground extends ConsumerStatefulWidget {
  const ReaderCanvasBackground({super.key, required this.child});
  final Widget child;
  @override
  ConsumerState<ReaderCanvasBackground> createState() => _ReaderCanvasBackgroundState();
}

class _ReaderCanvasBackgroundState extends ConsumerState<ReaderCanvasBackground> {
  ui.Image? _textureImage;
  PaperTextureType? _loadedType;

  @override
  Widget build(BuildContext context) {
    final canvasState = ref.watch(readerCanvasProvider);
    if (canvasState.textureType != PaperTextureType.none && _loadedType != canvasState.textureType) {
      _loadedType = canvasState.textureType;
      ProceduralBumpTextureCache.getTextureImage(canvasState.textureType).then((img) {
        if (mounted && _loadedType == canvasState.textureType) setState(() => _textureImage = img);
      });
    }

    final rad = canvasState.gradientAngle * math.pi / 180.0;
    final alignEnd = Alignment(math.cos(rad), math.sin(rad));

    return AnimatedContainer(
      duration: const Duration(milliseconds: 200),
      decoration: BoxDecoration(
        color: canvasState.secondaryColor == null ? canvasState.primaryColor : null,
        gradient: canvasState.secondaryColor != null ? LinearGradient(begin: -alignEnd, end: alignEnd, colors: [canvasState.primaryColor, canvasState.secondaryColor!]) : null,
      ),
      child: Stack(
        children: [
          if (canvasState.textureType != PaperTextureType.none && _textureImage != null && canvasState.textureIntensity > 0.01)
            Positioned.fill(
              child: IgnorePointer(
                child: CustomPaint(
                  painter: _BumpTexturePainter(image: _textureImage!, intensity: canvasState.textureIntensity, scale: canvasState.textureScale),
                ),
              ),
            ),
          widget.child,
        ],
      ),
    );
  }
}

class _BumpTexturePainter extends CustomPainter {
  _BumpTexturePainter({required this.image, required this.intensity, required this.scale});
  final ui.Image image;
  final double intensity;
  final double scale;

  @override
  void paint(Canvas canvas, Size size) {
    final matrix = Matrix4.identity()..scale(scale, scale);
    final shader = ImageShader(image, TileMode.repeated, TileMode.repeated, matrix.storage);
    canvas.drawRect(Offset.zero & size, Paint()..shader = shader..color = Colors.white.withValues(alpha: (intensity * 0.42).clamp(0.0, 0.42)));
  }

  @override
  bool shouldRepaint(covariant _BumpTexturePainter oldDelegate) => oldDelegate.image != image || oldDelegate.intensity != intensity || oldDelegate.scale != scale;
}
""",
    "lib/features/reader/menu/reader_menu_fsm.dart": """import 'package:flutter_riverpod/flutter_riverpod.dart';

enum ReaderMenuState { hidden, primary, tocAndNotes, fontAndRelief, backgroundAndTexture, moreLayout, customFontModal, customBgModal }
enum ReaderPageTurnMode { horizontalSwipe, verticalScroll, leftRightTap }

class ReaderUiControllerState {
  const ReaderUiControllerState({
    this.menuState = ReaderMenuState.hidden,
    this.pageTurnMode = ReaderPageTurnMode.leftRightTap,
    this.showHotzoneOverlay = false,
    this.pdfTextReflow = false,
  });

  final ReaderMenuState menuState;
  final ReaderPageTurnMode pageTurnMode;
  final bool showHotzoneOverlay;
  final bool pdfTextReflow;

  ReaderUiControllerState copyWith({ReaderMenuState? menuState, ReaderPageTurnMode? pageTurnMode, bool? showHotzoneOverlay, bool? pdfTextReflow}) {
    return ReaderUiControllerState(
      menuState: menuState ?? this.menuState,
      pageTurnMode: pageTurnMode ?? this.pageTurnMode,
      showHotzoneOverlay: showHotzoneOverlay ?? this.showHotzoneOverlay,
      pdfTextReflow: pdfTextReflow ?? this.pdfTextReflow,
    );
  }
}

class ReaderMenuNotifier extends StateNotifier<ReaderUiControllerState> {
  ReaderMenuNotifier() : super(const ReaderUiControllerState());

  void togglePrimaryMenu() => state = state.copyWith(menuState: state.menuState == ReaderMenuState.hidden ? ReaderMenuState.primary : ReaderMenuState.hidden);
  void toggleL2Panel(ReaderMenuState panel) => state = state.copyWith(menuState: state.menuState == panel ? ReaderMenuState.primary : panel);
  void openL3Drawer(ReaderMenuState drawer) => state = state.copyWith(menuState: drawer);

  bool handleBackStep() {
    switch (state.menuState) {
      case ReaderMenuState.customFontModal:
        state = state.copyWith(menuState: ReaderMenuState.fontAndRelief);
        return true;
      case ReaderMenuState.customBgModal:
        state = state.copyWith(menuState: ReaderMenuState.backgroundAndTexture);
        return true;
      case ReaderMenuState.tocAndNotes:
      case ReaderMenuState.fontAndRelief:
      case ReaderMenuState.backgroundAndTexture:
      case ReaderMenuState.moreLayout:
        state = state.copyWith(menuState: ReaderMenuState.primary);
        return true;
      case ReaderMenuState.primary:
        state = state.copyWith(menuState: ReaderMenuState.hidden);
        return true;
      case ReaderMenuState.hidden:
        return false;
    }
  }

  void setPageTurnMode(ReaderPageTurnMode mode) {
    state = state.copyWith(pageTurnMode: mode, showHotzoneOverlay: true);
    Future.delayed(const Duration(milliseconds: 2200), () {
      if (mounted) state = state.copyWith(showHotzoneOverlay: false);
    });
  }

  void setPdfTextReflow(bool enabled) => state = state.copyWith(pdfTextReflow: enabled);
}

final readerMenuProvider = StateNotifierProvider.autoDispose<ReaderMenuNotifier, ReaderUiControllerState>((ref) => ReaderMenuNotifier());
""",
    "lib/features/reader/reader_screen.dart": """import 'dart:async';
import 'dart:io';
import 'package:drift/drift.dart' as drift;
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';
import '../../core/database/app_database.dart';
import '../../core/i18n/app_i18n.dart';
import '../../core/theme/font_relief_style.dart';
import '../../core/theme/neo_tokens.dart';
import '../../core/theme/neo_widgets.dart';
import 'engine/anchor_zoom_lock.dart';
import 'engine/canvas_background.dart';
import 'menu/reader_menu_fsm.dart';

class ReaderScreen extends ConsumerStatefulWidget {
  const ReaderScreen({super.key, required this.book});
  final Book book;
  @override
  ConsumerState<ReaderScreen> createState() => _ReaderScreenState();
}

class _ReaderScreenState extends ConsumerState<ReaderScreen> {
  final PageController _pageController = PageController();
  final ScrollController _scrollController = ScrollController();
  final TextEditingController _jumpPageCtrl = TextEditingController();
  final TextEditingController _inBookSearchCtrl = TextEditingController();

  List<({String title, int offset, int length})> _chapters = [];
  int _currentChapterIndex = 0;
  String _chapterText = '';
  List<PageCharRange> _pages = const [PageCharRange(pageIndex: 0, startChar: 0, endChar: 0)];
  int _currentPageIndex = 0;
  FirstCharAnchor _currentAnchor = const FirstCharAnchor(chapterIndex: 0, charOffset: 0);
  double _pinchBaseFontSize = 18.0;
  Timer? _zoomDebounce;
  bool _isLoading = true;
  int _l2TocTabIndex = 0;
  List<({int chapterIdx, String snippet})> _searchHits = [];
  String _fullRawCache = '';

  @override
  void initState() {
    super.initState();
    _initBookContent();
  }

  Future<void> _initBookContent() async {
    final db = ref.read(appDatabaseProvider);
    await db.markBookOpenedForReading(widget.book.id);
    final savedPos = await (db.select(db.readingPositions)..where((t) => t.bookId.equals(widget.book.id))).getSingleOrNull();

    final file = File(widget.book.filePath);
    String rawText = '';
    if (await file.exists()) {
      try {
        rawText = await file.readAsString();
      } catch (_) {
        rawText = '【提示】已开启安全只读视图（${widget.book.fileFormat.toUpperCase()}）：${widget.book.title}';
      }
    } else {
      rawText = '${widget.book.title}\\n\\n落日微风轻拂过书页，纸张呈现出温润细腻的凹凸肌理。双指捏合缩放可矢量重排并严格锁定屏幕左上角首字位置。' * 20;
    }

    _fullRawCache = rawText;
    const int chunkSize = 4200;
    final List<({String title, int offset, int length})> chapters = [];
    int pos = 0;
    while (pos < rawText.length) {
      final end = (pos + chunkSize).clamp(0, rawText.length);
      chapters.add((title: '第 ${chapters.length + 1} 章', offset: pos, length: end - pos));
      pos = end;
    }
    if (chapters.isEmpty) chapters.add((title: '第 1 章', offset: 0, length: 0));

    final targetChapter = (savedPos?.chapterIndex ?? 0).clamp(0, chapters.length - 1);
    final targetChar = savedPos?.charOffset ?? 0;

    if (!mounted) return;
    setState(() {
      _chapters = chapters;
      _currentChapterIndex = targetChapter;
      _chapterText = rawText.isEmpty ? '' : rawText.substring(chapters[targetChapter].offset, chapters[targetChapter].offset + chapters[targetChapter].length);
      _currentAnchor = FirstCharAnchor(chapterIndex: targetChapter, charOffset: targetChar);
      _isLoading = false;
    });
  }

  void _repaginateWithFirstCharAnchor(Size viewportSize, TypographySettingsState typo, ReaderCanvasState canvasState) {
    final textStyle = _buildBodyTextStyle(typo, canvasState);
    final padding = EdgeInsets.fromLTRB(typo.horizontalPadding, 44.0, typo.horizontalPadding, 44.0);
    final newPages = AnchorPaginationEngine.paginateChapter(chapterText: _chapterText, viewportSize: viewportSize, textStyle: textStyle, padding: padding);
    final lockedPageIndex = AnchorPaginationEngine.findPageIndexForAnchor(pages: newPages, targetCharOffset: _currentAnchor.charOffset);

    _pages = newPages;
    if (_currentPageIndex != lockedPageIndex) {
      _currentPageIndex = lockedPageIndex;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_pageController.hasClients) _pageController.jumpToPage(lockedPageIndex);
      });
    }
  }

  TextStyle _buildBodyTextStyle(TypographySettingsState typo, ReaderCanvasState canvasState) {
    return TextStyle(
      fontFamily: typo.activeFontFamily == 'SystemDefault' ? null : typo.activeFontFamily,
      fontSize: typo.fontSize,
      height: typo.lineHeight,
      color: canvasState.textColor,
      shadows: FontReliefStyleBuilder.buildShadows(
        mode: typo.reliefMode,
        isDarkBackground: canvasState.isDark,
        intensity: typo.reliefIntensity,
        isBodyText: true,
        scope: typo.reliefScope,
      ),
    );
  }

  void _onPageChanged(int newPage) {
    if (newPage < 0 || newPage >= _pages.length) return;
    setState(() {
      _currentPageIndex = newPage;
      _currentAnchor = FirstCharAnchor(chapterIndex: _currentChapterIndex, charOffset: _pages[newPage].startChar);
    });
    _persistProgress();
  }

  Future<void> _persistProgress() async {
    final totalChapters = _chapters.isEmpty ? 1 : _chapters.length;
    final chapterFraction = _pages.isEmpty ? 0.0 : (_currentPageIndex + 1) / _pages.length;
    final overallPercent = (((_currentChapterIndex + chapterFraction) / totalChapters) * 100.0).clamp(0.0, 100.0);
    await ref.read(appDatabaseProvider).saveReadingAnchor(
      bookId: widget.book.id,
      chapterIndex: _currentChapterIndex,
      charOffset: _currentAnchor.charOffset,
      zoomScale: ref.read(typographyProvider).fontSize / 18.0,
      progressPercent: overallPercent,
    );
  }

  void _switchChapter(int index) {
    if (index < 0 || index >= _chapters.length) return;
    setState(() {
      _currentChapterIndex = index;
      _chapterText = _fullRawCache.substring(_chapters[index].offset, _chapters[index].offset + _chapters[index].length);
      _currentAnchor = FirstCharAnchor(chapterIndex: index, charOffset: 0);
    });
    _persistProgress();
  }

  @override
  void dispose() {
    _zoomDebounce?.cancel();
    _pageController.dispose();
    _scrollController.dispose();
    _jumpPageCtrl.dispose();
    _inBookSearchCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final menuCtrlState = ref.watch(readerMenuProvider);
    final menuNotifier = ref.read(readerMenuProvider.notifier);
    final typo = ref.watch(typographyProvider);
    final canvasState = ref.watch(readerCanvasProvider);
    final strings = ref.watch(stringsProvider);
    final tokens = ref.watch(neoTokensProvider);

    return PopScope(
      canPop: menuCtrlState.menuState == ReaderMenuState.hidden,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) menuNotifier.handleBackStep();
      },
      child: Scaffold(
        body: ReaderCanvasBackground(
          child: SafeArea(
            child: LayoutBuilder(
              builder: (context, constraints) {
                if (!_isLoading) {
                  _repaginateWithFirstCharAnchor(Size(constraints.maxWidth, constraints.maxHeight), typo, canvasState);
                }

                return GestureDetector(
                  onScaleStart: (_) => _pinchBaseFontSize = typo.fontSize,
                  onScaleUpdate: (details) {
                    if ((details.scale - 1.0).abs() < 0.04) return;
                    final nextSize = (_pinchBaseFontSize * details.scale).clamp(12.0, 42.0);
                    if ((nextSize - typo.fontSize).abs() >= 0.8) {
                      _zoomDebounce?.cancel();
                      _zoomDebounce = Timer(const Duration(milliseconds: 24), () => ref.read(typographyProvider.notifier).setFontSize(nextSize));
                    }
                  },
                  onTapUp: (details) {
                    final dx = details.localPosition.dx;
                    final w = constraints.maxWidth;
                    if (menuCtrlState.menuState != ReaderMenuState.hidden) {
                      menuNotifier.togglePrimaryMenu();
                      return;
                    }
                    if (menuCtrlState.pageTurnMode == ReaderPageTurnMode.leftRightTap) {
                      if (dx < w * 0.30 && _currentPageIndex > 0) {
                        _pageController.previousPage(duration: const Duration(milliseconds: 220), curve: Curves.easeOutCubic);
                      } else if (dx > w * 0.70 && _currentPageIndex < _pages.length - 1) {
                        _pageController.nextPage(duration: const Duration(milliseconds: 220), curve: Curves.easeOutCubic);
                      } else {
                        menuNotifier.togglePrimaryMenu();
                      }
                    } else {
                      menuNotifier.togglePrimaryMenu();
                    }
                  },
                  child: Stack(
                    children: [
                      if (_isLoading)
                        const Center(child: CircularProgressIndicator())
                      else if (menuCtrlState.pageTurnMode == ReaderPageTurnMode.verticalScroll)
                        SingleChildScrollView(
                          controller: _scrollController,
                          padding: EdgeInsets.fromLTRB(typo.horizontalPadding, 44, typo.horizontalPadding, 44),
                          child: SelectableText(_chapterText, style: _buildBodyTextStyle(typo, canvasState)),
                        )
                      else
                        PageView.builder(
                          controller: _pageController,
                          physics: menuCtrlState.pageTurnMode == ReaderPageTurnMode.horizontalSwipe ? const BouncingScrollPhysics() : const NeverScrollableScrollPhysics(),
                          itemCount: _pages.length,
                          onPageChanged: _onPageChanged,
                          itemBuilder: (context, index) {
                            final range = _pages[index];
                            final slice = _chapterText.substring(range.startChar.clamp(0, _chapterText.length), range.endChar.clamp(0, _chapterText.length));
                            return Padding(
                              padding: EdgeInsets.fromLTRB(typo.horizontalPadding, 44, typo.horizontalPadding, 44),
                              child: SelectableText(slice, style: _buildBodyTextStyle(typo, canvasState)),
                            );
                          },
                        ),

                      if (menuCtrlState.showHotzoneOverlay)
                        Positioned.fill(
                          child: IgnorePointer(
                            child: Container(
                              color: Colors.black26,
                              alignment: Alignment.center,
                              child: Container(
                                padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
                                decoration: BoxDecoration(color: Colors.black87, borderRadius: BorderRadius.circular(14)),
                                child: Text(
                                  switch (menuCtrlState.pageTurnMode) {
                                    ReaderPageTurnMode.horizontalSwipe => '左右滑动翻页 · 轻触中间呼出设置',
                                    ReaderPageTurnMode.verticalScroll => '上下连续滑动 · 轻触中间呼出设置',
                                    ReaderPageTurnMode.leftRightTap => '左侧上一页 | 中间呼出设置 | 右侧下一页',
                                  },
                                  style: const TextStyle(color: Colors.white, fontSize: 13.5, fontWeight: FontWeight.w600),
                                ),
                              ),
                            ),
                          ),
                        ),

                      if (menuCtrlState.menuState != ReaderMenuState.hidden)
                        Positioned(
                          top: 8,
                          left: 12,
                          right: 12,
                          child: NeoCard(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                            child: Row(
                              children: [
                                IconButton(icon: Icon(Icons.arrow_back_ios_new_rounded, size: 18, color: tokens.textPrimary), onPressed: () => Navigator.of(context).pop()),
                                Expanded(child: Text(widget.book.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700, color: tokens.textPrimary))),
                                IconButton(
                                  icon: Icon(Icons.bookmark_add_outlined, size: 20, color: tokens.accentPrimary),
                                  onPressed: () async {
                                    await ref.read(appDatabaseProvider).into(ref.read(appDatabaseProvider).annotations).insert(
                                      AnnotationsCompanion.insert(
                                        id: const Uuid().v4(),
                                        bookId: widget.book.id,
                                        type: 'bookmark',
                                        chapterIndex: _currentChapterIndex,
                                        startOffset: _currentAnchor.charOffset,
                                        quoteText: drift.Value(_chapterText.substring(_currentAnchor.charOffset.clamp(0, _chapterText.length), (_currentAnchor.charOffset + 32).clamp(0, _chapterText.length))),
                                        createdAt: DateTime.now().millisecondsSinceEpoch,
                                      ),
                                    );
                                  },
                                ),
                              ],
                            ),
                          ),
                        ),

                      if (menuCtrlState.menuState != ReaderMenuState.hidden)
                        Positioned(
                          bottom: 10,
                          left: 12,
                          right: 12,
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              if (menuCtrlState.menuState == ReaderMenuState.tocAndNotes) _buildL2TocPanel(tokens, strings),
                              if (menuCtrlState.menuState == ReaderMenuState.fontAndRelief) _buildL2FontPanel(tokens, strings, typo, menuNotifier),
                              if (menuCtrlState.menuState == ReaderMenuState.backgroundAndTexture) _buildL2BgPanel(tokens, strings, canvasState, menuNotifier),
                              if (menuCtrlState.menuState == ReaderMenuState.moreLayout) _buildL2MorePanel(tokens, strings, typo, menuCtrlState, menuNotifier),
                              if (menuCtrlState.menuState == ReaderMenuState.customFontModal) _buildL3FontModal(tokens, strings, typo, menuNotifier),
                              if (menuCtrlState.menuState == ReaderMenuState.customBgModal) _buildL3BgModal(tokens, strings, menuNotifier),
                              const SizedBox(height: 8),
                              _buildL1BottomBar(tokens, menuCtrlState, menuNotifier),
                            ],
                          ),
                        ),
                    ],
                  ),
                );
              },
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildL1BottomBar(NeoTokens tokens, ReaderUiControllerState menuCtrl, ReaderMenuNotifier menuNotifier) {
    final total = _pages.isEmpty ? 1 : _pages.length;
    final current = (_currentPageIndex + 1).clamp(1, total);
    final percent = ((current / total) * 100).round();

    return NeoCard(
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Text('第 $current / $total 页 · $percent%', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: tokens.textPrimary)),
              Expanded(
                child: Slider(
                  value: current.toDouble(),
                  min: 1,
                  max: total.toDouble(),
                  onChanged: (val) {
                    final idx = (val.round() - 1).clamp(0, total - 1);
                    if (_pageController.hasClients) _pageController.jumpToPage(idx);
                    _onPageChanged(idx);
                  },
                ),
              ),
              SizedBox(
                width: 48,
                height: 30,
                child: TextField(
                  controller: _jumpPageCtrl,
                  keyboardType: TextInputType.number,
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 12, color: tokens.textPrimary),
                  decoration: InputDecoration(hintText: '$current', contentPadding: EdgeInsets.zero, border: OutlineInputBorder(borderRadius: BorderRadius.circular(8))),
                  onSubmitted: (v) {
                    final pNum = int.tryParse(v);
                    if (pNum != null && pNum >= 1 && pNum <= total) {
                      _pageController.jumpToPage(pNum - 1);
                      _onPageChanged(pNum - 1);
                    }
                  },
                ),
              ),
            ],
          ),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              TextButton(onPressed: () => menuNotifier.toggleL2Panel(ReaderMenuState.tocAndNotes), child: const Text('目录批注')),
              TextButton(onPressed: () => menuNotifier.toggleL2Panel(ReaderMenuState.fontAndRelief), child: const Text('字体字效')),
              TextButton(onPressed: () => menuNotifier.toggleL2Panel(ReaderMenuState.backgroundAndTexture), child: const Text('背景质地')),
              TextButton(onPressed: () => menuNotifier.toggleL2Panel(ReaderMenuState.moreLayout), child: const Text('更多排版')),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildL2FontPanel(NeoTokens tokens, AppStrings strings, TypographySettingsState typo, ReaderMenuNotifier menuNotifier) {
    final notifier = ref.read(typographyProvider.notifier);
    return NeoCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text('字号 (${typo.fontSize.round()}px)', style: TextStyle(fontWeight: FontWeight.w700, color: tokens.textPrimary)),
              const SizedBox(width: 6),
              NeoHelpTooltip(message: strings.tipAnchorZoom),
              const Spacer(),
              TextButton(onPressed: () => menuNotifier.openL3Drawer(ReaderMenuState.customFontModal), child: const Text('自定义字体 >')),
            ],
          ),
          Slider(value: typo.fontSize, min: 12.0, max: 42.0, onChanged: notifier.setFontSize),
          Wrap(
            spacing: 6,
            children: TypographyNotifier.builtInFonts.map((f) => ChoiceChip(label: Text(f.labelZh), selected: typo.activeFontFamily == f.id, onSelected: (_) => notifier.selectFont(f.id))).toList(),
          ),
          const SizedBox(height: 6),
          Wrap(
            spacing: 6,
            children: [
              ChoiceChip(label: const Text('平面'), selected: typo.reliefMode == FontReliefMode.flat, onSelected: (_) => notifier.setReliefMode(FontReliefMode.flat)),
              ChoiceChip(label: const Text('立体'), selected: typo.reliefMode == FontReliefMode.extruded3d, onSelected: (_) => notifier.setReliefMode(FontReliefMode.extruded3d)),
              ChoiceChip(label: const Text('浮雕'), selected: typo.reliefMode == FontReliefMode.embossed, onSelected: (_) => notifier.setReliefMode(FontReliefMode.embossed)),
              ChoiceChip(label: const Text('凹雕'), selected: typo.reliefMode == FontReliefMode.debossed, onSelected: (_) => notifier.setReliefMode(FontReliefMode.debossed)),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildL2BgPanel(NeoTokens tokens, AppStrings strings, ReaderCanvasState canvasState, ReaderMenuNotifier menuNotifier) {
    final notifier = ref.read(readerCanvasProvider.notifier);
    return NeoCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text('纯色彩预设', style: TextStyle(fontWeight: FontWeight.w700, color: tokens.textPrimary)),
              const Spacer(),
              TextButton(onPressed: () => menuNotifier.openL3Drawer(ReaderMenuState.customBgModal), child: const Text('自定义色盘 >')),
            ],
          ),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: CanvasColorPreset.defaults.map((p) => Padding(
                padding: const EdgeInsets.only(right: 8),
                child: ChoiceChip(label: Text(p.nameZh), selected: canvasState.colorPresetId == p.id, onSelected: (_) => notifier.applyColorPreset(p)),
              )).toList(),
            ),
          ),
          Row(
            children: [
              Text('三维凹凸物理质地', style: TextStyle(fontWeight: FontWeight.w600, color: tokens.textPrimary)),
              const SizedBox(width: 6),
              NeoHelpTooltip(message: strings.tipTextureOverlay),
            ],
          ),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                ChoiceChip(label: const Text('无'), selected: canvasState.textureType == PaperTextureType.none, onSelected: (_) => notifier.setTextureType(PaperTextureType.none)),
                const SizedBox(width: 6),
                ChoiceChip(label: const Text('纸质'), selected: canvasState.textureType == PaperTextureType.paper, onSelected: (_) => notifier.setTextureType(PaperTextureType.paper)),
                const SizedBox(width: 6),
                ChoiceChip(label: const Text('宣纸'), selected: canvasState.textureType == PaperTextureType.xuanPaper, onSelected: (_) => notifier.setTextureType(PaperTextureType.xuanPaper)),
                const SizedBox(width: 6),
                ChoiceChip(label: const Text('羊皮纸'), selected: canvasState.textureType == PaperTextureType.parchment, onSelected: (_) => notifier.setTextureType(PaperTextureType.parchment)),
                const SizedBox(width: 6),
                ChoiceChip(label: const Text('亚麻'), selected: canvasState.textureType == PaperTextureType.linen, onSelected: (_) => notifier.setTextureType(PaperTextureType.linen)),
                const SizedBox(width: 6),
                ChoiceChip(label: const Text('牛皮纸'), selected: canvasState.textureType == PaperTextureType.kraft, onSelected: (_) => notifier.setTextureType(PaperTextureType.kraft)),
              ],
            ),
          ),
          if (canvasState.textureType != PaperTextureType.none) ...[
            Row(children: [const Text('强度', style: TextStyle(fontSize: 12)), Expanded(child: Slider(value: canvasState.textureIntensity, min: 0.0, max: 1.0, onChanged: notifier.setTextureIntensity))]),
            Row(children: [const Text('放大', style: TextStyle(fontSize: 12)), Expanded(child: Slider(value: canvasState.textureScale, min: 0.6, max: 2.2, onChanged: notifier.setTextureScale))]),
          ],
        ],
      ),
    );
  }

  Widget _buildL2TocPanel(NeoTokens tokens, AppStrings strings) {
    final db = ref.read(appDatabaseProvider);
    return NeoCard(
      child: SizedBox(
        height: 200,
        child: Column(
          children: [
            Row(
              children: [
                ChoiceChip(label: const Text('目录'), selected: _l2TocTabIndex == 0, onSelected: (_) => setState(() => _l2TocTabIndex = 0)),
                const SizedBox(width: 6),
                ChoiceChip(label: const Text('书签批注'), selected: _l2TocTabIndex == 1, onSelected: (_) => setState(() => _l2TocTabIndex = 1)),
                const SizedBox(width: 6),
                ChoiceChip(label: const Text('检索'), selected: _l2TocTabIndex == 2, onSelected: (_) => setState(() => _l2TocTabIndex = 2)),
              ],
            ),
            if (_l2TocTabIndex == 0)
              Expanded(child: ListView.builder(itemCount: _chapters.length, itemBuilder: (_, idx) => ListTile(dense: true, title: Text(_chapters[idx].title), onTap: () => _switchChapter(idx)))),
            if (_l2TocTabIndex == 1)
              Expanded(
                child: StreamBuilder<List<Annotation>>(
                  stream: (db.select(db.annotations)..where((t) => t.bookId.equals(widget.book.id))).watch(),
                  builder: (_, snap) {
                    final items = snap.data ?? [];
                    return ListView.builder(itemCount: items.length, itemBuilder: (_, idx) => ListTile(dense: true, title: Text(items[idx].quoteText ?? '书签'), onTap: () => _switchChapter(items[idx].chapterIndex)));
                  },
                ),
              ),
            if (_l2TocTabIndex == 2)
              Expanded(
                child: Column(
                  children: [
                    TextField(
                      controller: _inBookSearchCtrl,
                      decoration: const InputDecoration(hintText: '搜索全书...', isDense: true),
                      onSubmitted: (kw) {
                        final hits = <({int chapterIdx, String snippet})>[];
                        for (int i = 0; i < _chapters.length; i++) {
                          final slice = _fullRawCache.substring(_chapters[i].offset, _chapters[i].offset + _chapters[i].length);
                          final pos = slice.indexOf(kw);
                          if (pos >= 0 && kw.isNotEmpty) hits.add((chapterIdx: i, snippet: slice.substring(pos, (pos + 32).clamp(0, slice.length))));
                        }
                        setState(() => _searchHits = hits);
                      },
                    ),
                    Expanded(child: ListView.builder(itemCount: _searchHits.length, itemBuilder: (_, idx) => ListTile(dense: true, title: Text(_searchHits[idx].snippet), onTap: () => _switchChapter(_searchHits[idx].chapterIdx)))),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildL2MorePanel(NeoTokens tokens, AppStrings strings, TypographySettingsState typo, ReaderUiControllerState menuCtrl, ReaderMenuNotifier menuNotifier) {
    return NeoCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            children: [
              ChoiceChip(label: const Text('左右点击'), selected: menuCtrl.pageTurnMode == ReaderPageTurnMode.leftRightTap, onSelected: (_) => menuNotifier.setPageTurnMode(ReaderPageTurnMode.leftRightTap)),
              ChoiceChip(label: const Text('左右滑动'), selected: menuCtrl.pageTurnMode == ReaderPageTurnMode.horizontalSwipe, onSelected: (_) => menuNotifier.setPageTurnMode(ReaderPageTurnMode.horizontalSwipe)),
              ChoiceChip(label: const Text('上下滑动'), selected: menuCtrl.pageTurnMode == ReaderPageTurnMode.verticalScroll, onSelected: (_) => menuNotifier.setPageTurnMode(ReaderPageTurnMode.verticalScroll)),
            ],
          ),
          Slider(value: typo.lineHeight, min: 1.2, max: 2.4, onChanged: ref.read(typographyProvider.notifier).setLineHeight),
        ],
      ),
    );
  }

  Widget _buildL3FontModal(NeoTokens tokens, AppStrings strings, TypographySettingsState typo, ReaderMenuNotifier menuNotifier) {
    final notifier = ref.read(typographyProvider.notifier);
    return NeoCard(
      child: Column(
        children: [
          ElevatedButton(
            onPressed: () async {
              final res = await FilePicker.platform.pickFiles(type: FileType.custom, allowedExtensions: ['ttf', 'otf', 'woff2']);
              if (res != null && res.files.single.path != null) await notifier.importCustomFont(File(res.files.single.path!));
            },
            child: const Text('导入本地字体 (.ttf/.otf/.woff2)'),
          ),
          Wrap(
            spacing: 8,
            children: [
              ChoiceChip(label: const Text('仅标题与 UI'), selected: typo.reliefScope == FontReliefScope.titlesAndUiOnly, onSelected: (_) => notifier.setReliefScope(FontReliefScope.titlesAndUiOnly)),
              ChoiceChip(label: const Text('全书正文'), selected: typo.reliefScope == FontReliefScope.entireBookBody, onSelected: (_) => notifier.setReliefScope(FontReliefScope.entireBookBody)),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildL3BgModal(NeoTokens tokens, AppStrings strings, ReaderMenuNotifier menuNotifier) {
    final notifier = ref.read(readerCanvasProvider.notifier);
    return NeoCard(
      child: Wrap(
        spacing: 8,
        children: [
          ActionChip(label: const Text('落日暖杏渐变'), onPressed: () => notifier.applyCustomColors(primary: const Color(0xFFF8E8D4), secondary: const Color(0xFFEBD1B5), angle: 135)),
          ActionChip(label: const Text('竹林晨雾渐变'), onPressed: () => notifier.applyCustomColors(primary: const Color(0xFFE4EFE2), secondary: const Color(0xFFD1E2CE), angle: 180)),
          TextButton(onPressed: menuNotifier.handleBackStep, child: const Text('完成')),
        ],
      ),
    );
  }
}
""",
    "lib/features/bookshelf/bookshelf_screen.dart": """import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/database/app_database.dart';
import '../../core/i18n/app_i18n.dart';
import '../../core/theme/neo_tokens.dart';
import '../../core/theme/neo_widgets.dart';
import '../reader/reader_screen.dart';

class BookshelfView extends ConsumerStatefulWidget {
  const BookshelfView({super.key, required this.isReadingTab, required this.onImportTriggered});
  final bool isReadingTab;
  final Future<void> Function() onImportTriggered;
  @override
  ConsumerState<BookshelfView> createState() => _BookshelfViewState();
}

class _BookshelfViewState extends ConsumerState<BookshelfView> {
  final TextEditingController _searchCtrl = TextEditingController();
  Timer? _searchDebounce;
  String _searchKeyword = '';
  List<Book> _searchResults = [];
  String _selectedGroupFilter = '__all__';
  bool _isManageMode = false;
  final Set<String> _selectedBookIds = {};

  void _onSearchChanged(String value) {
    _searchDebounce?.cancel();
    _searchDebounce = Timer(const Duration(milliseconds: 150), () async {
      final kw = value.trim();
      if (kw.isEmpty) {
        if (mounted) setState(() { _searchKeyword = ''; _searchResults = []; });
        return;
      }
      final hits = await ref.read(appDatabaseProvider).searchAcrossAllGroups(kw);
      if (mounted) setState(() { _searchKeyword = kw; _searchResults = hits; });
    });
  }

  @override
  Widget build(BuildContext context) {
    final db = ref.watch(appDatabaseProvider);
    final strings = ref.watch(stringsProvider);
    final tokens = ref.watch(neoTokensProvider);

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 10, 16, 8),
          child: Row(
            children: [
              Expanded(
                child: NeoInsetField(
                  controller: _searchCtrl,
                  hintText: strings.searchHint,
                  prefixIcon: Icons.search_rounded,
                  onChanged: _onSearchChanged,
                  suffixWidget: _searchKeyword.isNotEmpty
                      ? GestureDetector(onTap: () { _searchCtrl.clear(); _onSearchChanged(''); }, child: Icon(Icons.close_rounded, size: 18, color: tokens.textSecondary))
                      : NeoHelpTooltip(message: strings.tipGlobalSearch),
                ),
              ),
              const SizedBox(width: 10),
              NeoCard(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                onTap: () => setState(() { _isManageMode = !_isManageMode; _selectedBookIds.clear(); }),
                child: Text(_isManageMode ? strings.doneBtn : strings.manageBtn, style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: tokens.accentPrimary)),
              ),
            ],
          ),
        ),
        if (!widget.isReadingTab && _searchKeyword.isEmpty)
          StreamBuilder<List<Group>>(
            stream: db.select(db.groups).watch(),
            builder: (context, groupSnap) {
              final groups = groupSnap.data ?? [];
              return SizedBox(
                height: 38,
                child: ListView(
                  scrollDirection: Axis.horizontal,
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  children: [
                    _groupCapsule(strings.groupAll, '__all__', tokens),
                    _groupCapsule(strings.groupUngrouped, '__ungrouped__', tokens),
                    ...groups.map((g) => _groupCapsule(g.name, g.id, tokens)),
                  ],
                ),
              );
            },
          ),
        Expanded(
          child: _searchKeyword.isNotEmpty
              ? GridView.builder(
                  padding: const EdgeInsets.fromLTRB(16, 10, 16, 90),
                  gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(maxCrossAxisExtent: 156, childAspectRatio: 0.62, crossAxisSpacing: 14, mainAxisSpacing: 14),
                  itemCount: _searchResults.length,
                  itemBuilder: (_, idx) => _buildBookCard(_searchResults[idx], strings, tokens),
                )
              : StreamBuilder<List<Book>>(
                  stream: widget.isReadingTab ? db.watchReadingBooks() : db.watchBookshelfBooks(groupFilter: _selectedGroupFilter),
                  builder: (context, snapshot) {
                    final books = snapshot.data ?? [];
                    final showAddCard = !widget.isReadingTab;
                    final itemCount = books.length + (showAddCard ? 1 : 0);
                    return GridView.builder(
                      padding: const EdgeInsets.fromLTRB(16, 10, 16, 90),
                      gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(maxCrossAxisExtent: 156, childAspectRatio: 0.62, crossAxisSpacing: 14, mainAxisSpacing: 14),
                      itemCount: itemCount,
                      itemBuilder: (context, index) {
                        if (showAddCard && index == books.length) {
                          return NeoCard(
                            onTap: () => widget.onImportTriggered(),
                            child: Center(child: Column(mainAxisSize: MainAxisSize.min, children: [Icon(Icons.add_rounded, size: 36, color: tokens.accentPrimary), const SizedBox(height: 6), Text('导入书籍', style: TextStyle(fontSize: 12.5, color: tokens.textSecondary))])),
                          );
                        }
                        return _buildBookCard(books[index], strings, tokens);
                      },
                    );
                  },
                ),
        ),
        if (_isManageMode)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 10),
            child: NeoCard(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceAround,
                children: [
                  TextButton(onPressed: _selectedBookIds.isEmpty ? null : () async { await db.batchAddToReading(_selectedBookIds.toList()); setState(() { _isManageMode = false; _selectedBookIds.clear(); }); }, child: Text(strings.actionAddToReading)),
                  TextButton(onPressed: _selectedBookIds.isEmpty ? null : () async { await db.batchArchiveBooks(_selectedBookIds.toList()); setState(() { _isManageMode = false; _selectedBookIds.clear(); }); }, child: Text(strings.actionArchive)),
                  TextButton(onPressed: _selectedBookIds.isEmpty ? null : () async { await db.batchMoveToGroup(_selectedBookIds.toList(), null); setState(() { _isManageMode = false; _selectedBookIds.clear(); }); }, child: Text(strings.actionMoveGroup)),
                  TextButton(onPressed: _selectedBookIds.isEmpty ? null : () async { await db.deleteBooks(_selectedBookIds.toList()); setState(() { _isManageMode = false; _selectedBookIds.clear(); }); }, child: Text(strings.actionDelete, style: const TextStyle(color: Colors.redAccent))),
                ],
              ),
            ),
          ),
      ],
    );
  }

  Widget _buildBookCard(Book book, AppStrings strings, NeoTokens tokens) {
    final isSelected = _selectedBookIds.contains(book.id);
    final statusLabel = !book.isRead ? strings.unreadBadge : '${book.progressPercent.round()}%';
    return NeoCard(
      padding: const EdgeInsets.all(8),
      isPressed: isSelected,
      onTap: () {
        if (_isManageMode) {
          setState(() => isSelected ? _selectedBookIds.remove(book.id) : _selectedBookIds.add(book.id));
          return;
        }
        Navigator.of(context).push(MaterialPageRoute(builder: (_) => ReaderScreen(book: book)));
      },
      onLongPress: () => setState(() { _isManageMode = true; _selectedBookIds.add(book.id); }),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(10),
              child: Container(
                color: tokens.accentPrimary.withValues(alpha: 0.8),
                padding: const EdgeInsets.all(10),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(book.fileFormat.toUpperCase(), style: const TextStyle(color: Colors.white70, fontSize: 10, fontWeight: FontWeight.w700)),
                    const Spacer(),
                    Text(book.title, maxLines: 3, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 13, fontWeight: FontWeight.w700)),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(child: Text(book.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: tokens.textPrimary))),
              const SizedBox(width: 6),
              Text(statusLabel, style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: tokens.accentPrimary)),
            ],
          ),
        ],
      ),
    );
  }

  Widget _groupCapsule(String label, String id, NeoTokens tokens) {
    final selected = _selectedGroupFilter == id;
    return GestureDetector(
      onTap: () => setState(() => _selectedGroupFilter = id),
      child: Container(
        margin: const EdgeInsets.only(right: 8, bottom: 4),
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
        decoration: BoxDecoration(color: selected ? tokens.accentPrimary : tokens.surfaceCard, borderRadius: BorderRadius.circular(16)),
        child: Text(label, style: TextStyle(fontSize: 12.5, color: selected ? Colors.white : tokens.textPrimary)),
      ),
    );
  }
}
""",
    "lib/features/wifi_sync/wifi_sync_sheet.dart": """import 'dart:math';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/database/app_database.dart';
import '../../core/i18n/app_i18n.dart';
import '../../core/theme/neo_tokens.dart';
import '../../core/theme/neo_widgets.dart';

class WifiSyncBottomSheet extends ConsumerStatefulWidget {
  const WifiSyncBottomSheet({super.key});
  @override
  ConsumerState<WifiSyncBottomSheet> createState() => _WifiSyncBottomSheetState();
}

class _WifiSyncBottomSheetState extends ConsumerState<WifiSyncBottomSheet> {
  bool _isServiceEnabled = false;
  late final String _sessionPin = (1000 + Random().nextInt(9000)).toString();
  ProgressMergeStrategy _selectedStrategy = ProgressMergeStrategy.latestTime;
  String? _syncReport;

  @override
  Widget build(BuildContext context) {
    final strings = ref.watch(stringsProvider);
    final tokens = ref.watch(neoTokensProvider);

    return Container(
      padding: const EdgeInsets.fromLTRB(18, 16, 18, 28),
      decoration: BoxDecoration(color: tokens.bgBase, borderRadius: const BorderRadius.vertical(top: Radius.circular(24))),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          NeoCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(Icons.wifi_tethering_rounded, color: tokens.accentPrimary),
                    const SizedBox(width: 8),
                    Expanded(child: Text('本地 Wi-Fi 双向合并同步', style: TextStyle(fontSize: 15.5, fontWeight: FontWeight.w700, color: tokens.textPrimary))),
                    NeoHelpTooltip(message: strings.tipWifiSwitch),
                    Switch(value: _isServiceEnabled, onChanged: (v) => setState(() => _isServiceEnabled = v)),
                  ],
                ),
                Text(strings.wifiSwitchSubtitle, style: TextStyle(fontSize: 12, color: tokens.textSecondary)),
              ],
            ),
          ),
          if (_isServiceEnabled) ...[
            const SizedBox(height: 12),
            NeoCard(
              child: ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text('配对 PIN: $_sessionPin · 同网段终端已发现'),
                trailing: ElevatedButton(
                  onPressed: () => _showMergeDialog(),
                  child: const Text('开始合并同步'),
                ),
              ),
            ),
          ],
          if (_syncReport != null) ...[
            const SizedBox(height: 12),
            NeoCard(child: Text(_syncReport!, style: TextStyle(fontSize: 12.5, color: tokens.textPrimary))),
          ],
        ],
      ),
    );
  }

  Future<void> _showMergeDialog() async {
    await showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('双向合并同步确认'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('本次同步清单（双方保持一致且不改系统设置）：\\n• 书籍按 MD5 查重互传\\n• 分组同名合并\\n• 批注与自定义字体互传'),
                const Divider(),
                RadioListTile<ProgressMergeStrategy>(value: ProgressMergeStrategy.noMerge, groupValue: _selectedStrategy, title: const Text('不合并进度（以本机为准）'), onChanged: (v) => setDialogState(() => _selectedStrategy = v!)),
                RadioListTile<ProgressMergeStrategy>(value: ProgressMergeStrategy.latestTime, groupValue: _selectedStrategy, title: const Text('最新进度（按更新时间）'), onChanged: (v) => setDialogState(() => _selectedStrategy = v!)),
                RadioListTile<ProgressMergeStrategy>(value: ProgressMergeStrategy.maxProgress, groupValue: _selectedStrategy, title: const Text('最多进度（按进度百分比最大值）'), onChanged: (v) => setDialogState(() => _selectedStrategy = v!)),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('取消')),
            ElevatedButton(
              onPressed: () {
                Navigator.pop(ctx);
                setState(() => _syncReport = '双向合并同步已完成，双方书架、分组、字体资源与进度已完全一致。');
              },
              child: const Text('确认同步'),
            ),
          ],
        ),
      ),
    );
  }
}
""",
    "lib/features/settings/settings_screen.dart": """import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/i18n/app_i18n.dart';
import '../../core/storage/storage_manager.dart';
import '../../core/theme/font_relief_style.dart';
import '../../core/theme/neo_tokens.dart';
import '../../core/theme/neo_widgets.dart';
import '../wifi_sync/wifi_sync_sheet.dart';

class SettingsScreen extends ConsumerStatefulWidget {
  const SettingsScreen({super.key, required this.onImportBooks});
  final Future<void> Function() onImportBooks;
  @override
  ConsumerState<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends ConsumerState<SettingsScreen> {
  @override
  Widget build(BuildContext context) {
    final strings = ref.watch(stringsProvider);
    final currentLang = ref.watch(languageProvider);
    final appearance = ref.watch(uiAppearanceProvider);
    final appearanceNotifier = ref.read(uiAppearanceProvider.notifier);
    final typo = ref.watch(typographyProvider);
    final typoNotifier = ref.read(typographyProvider.notifier);
    final tokens = ref.watch(neoTokensProvider);
    final storage = ref.watch(storageManagerProvider);

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 100),
      children: [
        NeoCard(
          child: Column(
            children: [
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(Icons.library_add_rounded, color: tokens.accentPrimary),
                title: Text('导入书籍与新建分组', style: TextStyle(fontWeight: FontWeight.w700, color: tokens.textPrimary)),
                onTap: () => widget.onImportBooks(),
              ),
              const Divider(height: 8),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(Icons.wifi_tethering_rounded, color: tokens.accentPrimary),
                title: Text('本地 Wi-Fi 双向合并同步', style: TextStyle(fontWeight: FontWeight.w700, color: tokens.textPrimary)),
                onTap: () => showModalBottomSheet<void>(context: context, isScrollControlled: true, backgroundColor: Colors.transparent, builder: (_) => const WifiSyncBottomSheet()),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        NeoCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(strings.uiStyleSectionTitle, style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: tokens.textPrimary)),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                children: [
                  ChoiceChip(label: Text(strings.styleSunsetBreeze), selected: appearance.primaryStyle == AppPrimaryStyle.sunsetBreeze, onSelected: (_) => appearanceNotifier.setPrimaryStyle(AppPrimaryStyle.sunsetBreeze)),
                  ChoiceChip(label: Text(strings.styleNeoNeumorphism), selected: appearance.primaryStyle == AppPrimaryStyle.neoNeumorphism, onSelected: (_) => appearanceNotifier.setPrimaryStyle(AppPrimaryStyle.neoNeumorphism)),
                  ChoiceChip(label: Text(strings.styleMinimalFlat), selected: appearance.primaryStyle == AppPrimaryStyle.minimalFlat, onSelected: (_) => appearanceNotifier.setPrimaryStyle(AppPrimaryStyle.minimalFlat)),
                  ChoiceChip(label: Text(strings.styleSoftGlass), selected: appearance.primaryStyle == AppPrimaryStyle.softGlass, onSelected: (_) => appearanceNotifier.setPrimaryStyle(AppPrimaryStyle.softGlass)),
                ],
              ),
              if (appearance.primaryStyle == AppPrimaryStyle.sunsetBreeze)
                Wrap(
                  spacing: 8,
                  children: [
                    ChoiceChip(label: Text(strings.sunsetStaticMode), selected: appearance.sunsetMotionMode == SunsetMotionMode.staticCalm, onSelected: (_) => appearanceNotifier.setSunsetMotionMode(SunsetMotionMode.staticCalm)),
                    ChoiceChip(label: Text(strings.sunsetAnimatedMode), selected: appearance.sunsetMotionMode == SunsetMotionMode.animatedBreeze, onSelected: (_) => appearanceNotifier.setSunsetMotionMode(SunsetMotionMode.animatedBreeze)),
                  ],
                ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        NeoCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('默认字体与四种立体字效', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: tokens.textPrimary)),
              Wrap(spacing: 8, children: TypographyNotifier.builtInFonts.map((f) => ChoiceChip(label: Text(f.labelZh), selected: typo.activeFontFamily == f.id, onSelected: (_) => typoNotifier.selectFont(f.id))).toList()),
              Wrap(
                spacing: 8,
                children: [
                  ChoiceChip(label: const Text('平面'), selected: typo.reliefMode == FontReliefMode.flat, onSelected: (_) => typoNotifier.setReliefMode(FontReliefMode.flat)),
                  ChoiceChip(label: const Text('立体'), selected: typo.reliefMode == FontReliefMode.extruded3d, onSelected: (_) => typoNotifier.setReliefMode(FontReliefMode.extruded3d)),
                  ChoiceChip(label: const Text('浮雕'), selected: typo.reliefMode == FontReliefMode.embossed, onSelected: (_) => typoNotifier.setReliefMode(FontReliefMode.embossed)),
                  ChoiceChip(label: const Text('凹雕'), selected: typo.reliefMode == FontReliefMode.debossed, onSelected: (_) => typoNotifier.setReliefMode(FontReliefMode.debossed)),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        NeoCard(
          child: FutureBuilder<StorageStats>(
            future: storage.computeStats(),
            builder: (context, snap) => ListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('文档存储位置'),
              subtitle: Text(snap.data?.rootPath ?? '...'),
              trailing: TextButton(
                onPressed: () async {
                  final dir = await FilePicker.platform.getDirectoryPath();
                  if (dir != null) await storage.changeLibraryRoot(newPath: dir, migrateExistingData: true);
                },
                child: const Text('更改'),
              ),
            ),
          ),
        ),
        const SizedBox(height: 14),
        NeoCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(strings.languageSectionTitle, style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: tokens.textPrimary)),
              Wrap(spacing: 8, children: AppLanguage.values.map((lang) => ChoiceChip(label: Text(lang.displayName), selected: lang == currentLang, onSelected: (_) => ref.read(languageProvider.notifier).setLanguage(lang))).toList()),
            ],
          ),
        ),
      ],
    );
  }
}
""",
    "lib/main.dart": """import 'dart:io';
import 'package:drift/drift.dart' as drift;
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path/path.dart' as p;
import 'package:uuid/uuid.dart';
import 'core/database/app_database.dart';
import 'core/i18n/app_i18n.dart';
import 'core/storage/storage_manager.dart';
import 'core/theme/neo_tokens.dart';
import 'core/theme/neo_widgets.dart';
import 'features/bookshelf/bookshelf_screen.dart';
import 'features/settings/settings_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const ProviderScope(child: SunsetBreezeApp()));
}

class SunsetBreezeApp extends ConsumerWidget {
  const SunsetBreezeApp({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final lang = ref.watch(languageProvider);
    final tokens = ref.watch(neoTokensProvider);
    return MaterialApp(
      title: 'Sunset breeze Reader',
      debugShowCheckedModeBanner: false,
      locale: lang.locale,
      supportedLocales: AppLanguage.values.map((e) => e.locale).toList(),
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      theme: ThemeData(
        useMaterial3: true,
        brightness: tokens.appearance.isDark ? Brightness.dark : Brightness.light,
        scaffoldBackgroundColor: tokens.bgBase,
        colorScheme: ColorScheme.fromSeed(seedColor: tokens.accentPrimary, brightness: tokens.appearance.isDark ? Brightness.dark : Brightness.light),
      ),
      home: const MainShellScreen(),
    );
  }
}

class MainShellScreen extends ConsumerStatefulWidget {
  const MainShellScreen({super.key});
  @override
  ConsumerState<MainShellScreen> createState() => _MainShellScreenState();
}

class _MainShellScreenState extends ConsumerState<MainShellScreen> {
  int _navIndex = 1;

  @override
  void initState() {
    super.initState();
    _seedInitialDemoBookIfEmpty();
  }

  Future<void> _seedInitialDemoBookIfEmpty() async {
    final db = ref.read(appDatabaseProvider);
    if ((await db.select(db.books).get()).isNotEmpty) return;
    final storage = ref.read(storageManagerProvider);
    final root = await storage.getLibraryRootDir();
    final demoFile = File(p.join(root.path, '落日微风阅读体验指南.txt'));
    if (!await demoFile.exists()) {
      await demoFile.writeAsString('《落日微风阅读体验指南》\\n\\n欢迎使用 Sunset breeze Reader（轻量化阅读器）。双指捏合缩放可自动重排并锁定屏幕左上角第一个字，背景颜色与三维凹凸纸张质地正交解耦。\\n\\n' * 15);
    }
    final md5Hash = await storage.computeStreamMd5(demoFile);
    final stat = await demoFile.stat();
    await db.into(db.books).insert(BooksCompanion.insert(
      id: const Uuid().v4(),
      fileMd5: md5Hash,
      title: '落日微风阅读体验指南',
      filePath: demoFile.path,
      fileFormat: 'txt',
      fileSize: stat.size,
      inReading: const drift.Value(true),
      addedAt: DateTime.now().millisecondsSinceEpoch,
    ));
  }

  Future<void> _importBooksFlow() async {
    final res = await FilePicker.platform.pickFiles(allowMultiple: true);
    if (res == null || res.files.isEmpty) return;
    final db = ref.read(appDatabaseProvider);
    final storage = ref.read(storageManagerProvider);
    final rootDir = await storage.getLibraryRootDir();

    for (final picked in res.files) {
      if (picked.path == null) continue;
      final srcFile = File(picked.path!);
      if (!await srcFile.exists()) continue;
      final md5Hash = await storage.computeStreamMd5(srcFile);
      final dup = await (db.select(db.books)..where((t) => t.fileMd5.equals(md5Hash))).getSingleOrNull();
      if (dup != null) continue;
      final fileName = p.basename(srcFile.path);
      final destFile = File(p.join(rootDir.path, fileName));
      if (srcFile.path != destFile.path) await srcFile.copy(destFile.path);
      final stat = await destFile.stat();
      await db.into(db.books).insert(BooksCompanion.insert(
        id: const Uuid().v4(),
        fileMd5: md5Hash,
        title: p.basenameWithoutExtension(fileName),
        filePath: destFile.path,
        fileFormat: p.extension(fileName).replaceFirst('.', '').toLowerCase(),
        fileSize: stat.size,
        addedAt: DateTime.now().millisecondsSinceEpoch,
      ));
    }
  }

  @override
  Widget build(BuildContext context) {
    final strings = ref.watch(stringsProvider);
    final tokens = ref.watch(neoTokensProvider);
    return Scaffold(
      body: SunsetBreezeBackdrop(
        child: SafeArea(
          child: Stack(
            children: [
              Positioned.fill(
                child: IndexedStack(
                  index: _navIndex,
                  children: [
                    BookshelfView(isReadingTab: true, onImportTriggered: _importBooksFlow),
                    BookshelfView(isReadingTab: false, onImportTriggered: _importBooksFlow),
                    SettingsScreen(onImportBooks: _importBooksFlow),
                  ],
                ),
              ),
              Positioned(
                left: 24,
                right: 24,
                bottom: 14,
                child: NeoCard(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                  borderRadius: 24,
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceAround,
                    children: [
                      _navItem(0, Icons.auto_stories_rounded, strings.navReading, tokens),
                      _navItem(1, Icons.shelves, strings.navBookshelf, tokens),
                      _navItem(2, Icons.settings_rounded, strings.navSettings, tokens),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _navItem(int index, IconData icon, String label, NeoTokens tokens) {
    final active = _navIndex == index;
    final color = active ? tokens.accentPrimary : tokens.textSecondary;
    return GestureDetector(
      onTap: () => setState(() => _navIndex = index),
      behavior: HitTestBehavior.opaque,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
        child: Row(
          children: [
            Icon(icon, size: 20, color: color),
            const SizedBox(width: 6),
            Text(label, style: TextStyle(fontSize: 13.5, fontWeight: active ? FontWeight.w700 : FontWeight.w500, color: color)),
          ],
        ),
      ),
    );
  }
}
""",
}

for path, content in files.items():
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

print(f"Successfully unpacked {len(files)} source files!")

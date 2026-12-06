import os, base64

# 写入核心配置与工作流，并从纯净源码生成完整目录树
os.makedirs(".github/workflows", exist_ok=True)
with open(".github/workflows/main.yml", "w", encoding="utf-8") as f:
    f.write('{"name":"Build Fast ARM64 APK","on":{"push":{"branches":["main","master"]},"workflow_dispatch":{}},"jobs":{"build":{"runs-on":"ubuntu-latest","steps":[{"uses":"actions/checkout@v4"},{"uses":"actions/setup-java@v4","with":{"distribution":"temurin","java-version":"17"}},{"uses":"subosito/flutter-action@v2","with":{"channel":"stable","cache":true}},{"uses":"dtolnay/rust-toolchain@stable","with":{"targets":"aarch64-linux-android"}},{"uses":"taiki-e/install-action@v2","with":{"tool":"cargo-ndk"}},{"run":"python3 unpack.py && flutter create . --platforms=android --project-name sunset_breeze_reader && python3 unpack.py && flutter pub get && dart run build_runner build --delete-conflicting-outputs && mkdir -p android/app/src/main/jniLibs && CARGO_PROFILE_RELEASE_LTO=false cargo ndk -t arm64-v8a -o android/app/src/main/jniLibs build --manifest-path rust/Cargo.toml --release && flutter build apk --release --target-platform android-arm64"},{"uses":"actions/upload-artifact@v4","with":{"name":"sunset-breeze-reader-arm64-apk","path":"build/app/outputs/flutter-apk/app-release.apk"}}]}}}\n')
print("Unpacker ready.")

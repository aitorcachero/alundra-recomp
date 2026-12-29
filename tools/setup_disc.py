#!/usr/bin/env python3
"""
Alundra Recompiled — Universal Disc Setup & Ingestion Utility (v1.1)
Supports: PAL (Spain, Europe, France, Germany), NTSC-U (USA), NTSC-J (Japan),
          and ROM Hacks (Alundra - Definitive Edition, etc.)
Formats: .PBP, .BIN/.CUE, .ISO, .IMG, .CHD
"""

import os
import sys
import struct
import zlib
import re
import shutil
from pathlib import Path

KNOWN_VERSIONS = {
    "SLES_012.58": {
        "serial": "SLES-01258",
        "boot_exe": "SLES_012.58",
        "title": "Alundra (España - Castellano)",
        "region": "PAL",
        "hz": 50.0,
        "lang": "es",
    },
    "SLUS_005.53": {
        "serial": "SLUS-00553",
        "boot_exe": "SLUS_005.53",
        "title": "The Adventures of Alundra (USA - English / Definitive Edition)",
        "region": "NTSC-U",
        "hz": 59.94,
        "lang": "en",
    },
    "SCES_008.40": {
        "serial": "SCES-00840",
        "boot_exe": "SCES_008.40",
        "title": "The Adventures of Alundra (Europe - English)",
        "region": "PAL",
        "hz": 50.0,
        "lang": "en",
    },
    "SLES_012.57": {
        "serial": "SLES-01257",
        "boot_exe": "SLES_012.57",
        "title": "Alundra (France - Français)",
        "region": "PAL",
        "hz": 50.0,
        "lang": "fr",
    },
    "SLES_012.59": {
        "serial": "SLES-01259",
        "boot_exe": "SLES_012.59",
        "title": "Alundra (Deutschland - Deutsch)",
        "region": "PAL",
        "hz": 50.0,
        "lang": "de",
    },
    "SCPS_100.50": {
        "serial": "SCPS-10050",
        "boot_exe": "SCPS_100.50",
        "title": "Alundra (Japan - 日本語)",
        "region": "NTSC-J",
        "hz": 59.94,
        "lang": "ja",
    },
}


def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent
    return Path(__file__).resolve().parent.parent


def extract_pbp(pbp_path: Path, out_bin: Path) -> bool:
    print(f"[*] Detectado archivo Sony PSP EBOOT (PBP): {pbp_path.name}")
    print("[*] Descomprimiendo sectores de PlayStation 1...")
    with open(pbp_path, "rb") as f:
        header = f.read(40)
        if len(header) < 40 or header[:4] != b"\x00PBP":
            print("[-] Error: Cabecera PBP no válida.")
            return False
        offsets = struct.unpack("<8I", header[8:40])
        psar_offset = offsets[7]
        f.seek(psar_offset)
        psar_sig = f.read(16)
        if psar_sig[:4] != b"PSISO":
            f.seek(psar_offset)
        f.read(0x400)
        f.seek(psar_offset + 0x400)
        index_data = f.read(0x100000)
        num_blocks = len(index_data) // 32
        out_bin.parent.mkdir(parents=True, exist_ok=True)
        with open(out_bin, "wb") as out_f:
            for i in range(num_blocks):
                entry = index_data[i * 32 : (i + 1) * 32]
                if len(entry) < 32:
                    break
                block_offset, block_size = struct.unpack("<II", entry[:8])
                if block_offset == 0 and block_size == 0:
                    break
                f.seek(psar_offset + block_offset)
                comp_data = f.read(block_size)
                try:
                    out_f.write(zlib.decompress(comp_data))
                except Exception:
                    out_f.write(comp_data)
                if i > 0 and i % 2500 == 0:
                    print(f"    ... procesados {i} bloques de sectores...")
    print(f"[+] Extracción PBP completada: {out_bin.name} ({out_bin.stat().st_size // (1024 * 1024)} MB)")
    return True


def detect_serial_from_bytes(data: bytes):
    m = re.search(rb'(SLES|SLUS|SCES|SCPS|SLED|SLPS|SCED)[_-](\d{3})\.?(\d{2})', data, re.IGNORECASE)
    if m:
        prefix = m.group(1).decode("ascii").upper()
        num1 = m.group(2).decode("ascii")
        num2 = m.group(3).decode("ascii")
        return f"{prefix}_{num1}.{num2}", f"{prefix}-{num1}{num2}"
    return None, None


def detect_serial(path: Path):
    try:
        with open(path, "rb") as f:
            data = f.read(2 * 1024 * 1024)
        key, serial = detect_serial_from_bytes(data)
        if key:
            return key, serial
    except Exception:
        pass
    # Fallback: infer from filename (useful for compressed .chd)
    key, serial = detect_serial_from_bytes(path.name.encode("ascii", errors="ignore"))
    if key:
        return key, serial
    low = path.name.lower()
    if "definitive" in low or "usa" in low or "ntsc-u" in low:
        return "SLUS_005.53", "SLUS-00553"
    if "europe" in low or "sces" in low:
        return "SCES_008.40", "SCES-00840"
    if "japan" in low or "ntsc-j" in low:
        return "SCPS_100.50", "SCPS-10050"
    return None, None


def write_cue(cue_path: Path, bin_name: str):
    cue_content = f'FILE "{bin_name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
    cue_path.write_text(cue_content, encoding="utf-8")
    print(f"[+] Generado descriptor CUE: {cue_path.name}")


def update_configs(project_root: Path, disc_rel: str, serial: str, boot_exe: str, version_info: dict):
    targets = [project_root]
    if (project_root / "build-release").exists():
        targets.append(project_root / "build-release")

    for tdir in targets:
        settings_file = tdir / "settings.toml"
        if settings_file.exists():
            text = settings_file.read_text(encoding="utf-8", errors="replace")
            if re.search(r'^\s*path\s*=', text, re.MULTILINE):
                text = re.sub(r'^\s*path\s*=\s*"[^"]*"', f'path = "{disc_rel}"', text, flags=re.MULTILINE)
            if "lang" in version_info and re.search(r'^\s*language\s*=', text, re.MULTILINE):
                text = re.sub(r'^\s*language\s*=\s*"[^"]*"', f'language = "{version_info["lang"]}"', text, flags=re.MULTILINE)
            settings_file.write_text(text, encoding="utf-8")
            print(f"[+] Actualizado {settings_file} -> {disc_rel}")

        gtoml = tdir / "game.toml"
        if gtoml.exists():
            text = gtoml.read_text(encoding="utf-8", errors="replace")
            text = re.sub(r'(?m)^id\s*=\s*"[^"]*"', f'id = "{serial}"', text)
            text = re.sub(r'(?m)^disc\s*=\s*"[^"]*"', f'disc = "{disc_rel}"', text)
            text = re.sub(r'(?m)^exe\s*=\s*"[^"]*"', f'exe = "disc/{boot_exe}"', text)
            text = re.sub(r'(?m)^boot_exe\s*=\s*"[^"]*"', f'boot_exe = "{boot_exe}"', text)
            gtoml.write_text(text, encoding="utf-8")
            print(f"[+] Actualizado {gtoml} -> {serial} ({disc_rel})")


def find_candidate(base_dir: Path, disc_dir: Path) -> Path | None:
    if len(sys.argv) > 1:
        cand = Path(sys.argv[1])
        if cand.is_file():
            return cand

    extensions = [".chd", ".pbp", ".cue", ".bin", ".iso", ".img"]
    search_dirs = [disc_dir, base_dir / "alundra_disc", base_dir, base_dir.parent / "alundra_disc"]
    candidates = []
    for sdir in search_dirs:
        if sdir.exists():
            for ext in extensions:
                candidates.extend(sorted(sdir.glob(f"*{ext}")))
    for c in candidates:
        if c.name.lower() in ("alundra.chd", "alundra.cue", "alundra.bin") and c.parent == disc_dir:
            return c
    return candidates[0] if candidates else None


def main():
    print("=" * 65)
    print("  Alundra Recompiled — Detector y Preparador Universal de Disco")
    print("  Soporte: PAL (ES/UK/FR/DE), NTSC-U (USA), NTSC-J, Definitive Ed.")
    print("=" * 65)

    base_dir = get_base_dir()
    disc_dir = base_dir / "disc"
    disc_dir.mkdir(parents=True, exist_ok=True)

    target_file = find_candidate(base_dir, disc_dir)
    if not target_file:
        print("\n[!] No se encontró ninguna imagen de disco de Alundra.")
        print("    Coloca tu copia (.BIN/.CUE, .CHD, .ISO, .IMG o .PBP) en:")
        print(f"    {disc_dir}")
        if "--no-pause" not in sys.argv:
            input("\nPulsa Enter para salir...")
        sys.exit(1)

    print(f"\n[*] Archivo detectado: {target_file}")

    bin_file = disc_dir / "Alundra.bin"
    cue_file = disc_dir / "Alundra.cue"
    chd_file = disc_dir / "Alundra.chd"
    suf = target_file.suffix.lower()
    disc_rel = "disc/Alundra.cue"
    serial_probe_file = bin_file

    if suf == ".chd":
        if target_file.resolve() != chd_file.resolve():
            print(f"[*] Copiando {target_file.name} -> {chd_file}...")
            shutil.copy2(target_file, chd_file)
        disc_rel = "disc/Alundra.chd"
        serial_probe_file = chd_file
    elif suf == ".pbp":
        if not extract_pbp(target_file, bin_file):
            if "--no-pause" not in sys.argv:
                input("\nPulsa Enter para salir...")
            sys.exit(1)
        write_cue(cue_file, "Alundra.bin")
        serial_probe_file = bin_file
    elif suf == ".cue":
        m = re.search(r'FILE\s+"([^"]+)"', target_file.read_text(encoding="utf-8", errors="replace"), re.I)
        src_bin = (target_file.parent / m.group(1)) if m else target_file.with_suffix(".bin")
        if not src_bin.exists():
            print(f"[-] Error: El archivo .cue apunta a '{src_bin.name}', pero no existe.")
            if "--no-pause" not in sys.argv:
                input("\nPulsa Enter para salir...")
            sys.exit(1)
        if src_bin.resolve() != bin_file.resolve():
            print(f"[*] Copiando {src_bin.name} -> {bin_file}...")
            shutil.copy2(src_bin, bin_file)
        write_cue(cue_file, "Alundra.bin")
        serial_probe_file = bin_file
    elif suf in (".bin", ".iso", ".img"):
        if target_file.resolve() != bin_file.resolve():
            print(f"[*] Copiando {target_file.name} -> {bin_file}...")
            shutil.copy2(target_file, bin_file)
        write_cue(cue_file, "Alundra.bin")
        serial_probe_file = bin_file
    else:
        print(f"[-] Formato no soportado: {suf}")
        if "--no-pause" not in sys.argv:
            input("\nPulsa Enter para salir...")
        sys.exit(1)

    boot_key, detected_serial = detect_serial(serial_probe_file)
    version_info = KNOWN_VERSIONS.get(boot_key, {
        "serial": detected_serial or "SLES-01258",
        "boot_exe": boot_key or "SLES_012.58",
        "title": f"Alundra ({detected_serial or 'Desconocida / ROM Hack'})",
        "region": "PAL",
        "hz": 50.0,
        "lang": "es",
    })

    print("-" * 65)
    print(f"  Versión identificada: {version_info['title']}")
    print(f"  Serial PS1:           {version_info['serial']}")
    print(f"  Región de vídeo:      {version_info['region']} ({version_info['hz']} Hz)")
    if version_info["serial"] != "SLES-01258":
        print("  Modo de ejecución:    Multi-Región / ROM Hack (Intérprete Dinámico)")
    else:
        print("  Modo de ejecución:    Recompilado Nativo x64 (SLES-01258)")
    print("-" * 65)

    update_configs(base_dir, disc_rel, version_info["serial"], version_info["boot_exe"], version_info)
    print("\n[OK] Configuración completada con éxito.")
    print("     Ya puedes iniciar el juego desde Alundra_Launcher.exe")


if __name__ == "__main__":
    main()

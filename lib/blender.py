#
#     ▗ ▐▖  ▂▏  ▃▅ ▄▇▛▀▔
#    ▕█▁█▏▟▘▓▌▗▓▀▁ █▙▅▏
#    ▟█▜▓▕█▕█▘▓▘▝▒▏█▒▃▄▖ ▂           ▁  ▂▂▃▅▆▇▛
#    ▟▌▟▌▕█▓▀ ▜▅▆▛ ▀▀▔▔ ▟▓▏  ▅▅   ▄▇█▓▀▐██▛▀▀▔
#    ▔▏▓▘▕▃   ▁▂▂▄▄ ▃  ▗█▛  ▟█▓ ▕██▀▔  ▓█▂▃▖
#   ▗▆▖  ▓█▏▗▇█▒▛▀▔▐█▙ ▟▓▏ ▟█▜█▂▟█▏    ██▀▀▔
#   ███▏▟██▏▟█▒▂▂  ▓██▌█▛▗▆███▒▛▜█▄▂▂▃▃█▙▄▄▄▄▏
#  ▗██▒▓███▏██▓▛▘ ▕█████▌▐█▀▔▐█▙ ▀▜▓▛▀▔▀▀▀▀▔▔
#  ▟█▘██▛▓█▏█▙▂▂▃▃▕██░██▏▝▘  ▕██
#  █▌ ▝▘ ██▏▜▛▛▀▀▔ ▔▔ ▐█▏
#  ▝▏    ▜█▖
#        ▝█▏
#
# Extension Tooling: Shared formatting, checks and release tooling for Huge Menace's Blender extensions
# Copyright (C) 2026 Tristan S. & Ian J. (Huge Menace)
# ~~~


from .versions import Version


# This is the oldest Blender version that every extension supports. Each zip is validated and smoke tested with it.
MINIMUM = Version(4, 5, 0)

# This is the newest Blender release, and CI runs the smoke test with it
# as well. If Blender publishes a newer release, update this version.
LATEST = Version(5, 3, 0)

# These are the SHA-256 digests of the two versions' builds for each platform, which `install_blender.py`
# checks each download against. Blender 5.3 has no Intel Mac build. If either version changes,
# `python install_blender.py --digests` prints the digests Blender publishes for both. The new version's
# archives also need uploading to Huge Menace's copy, the first source `install_blender.py` lists.
DIGESTS = {
    MINIMUM: {
        "linux-x64": "1188b95cc12321c770b631939f7c25a096910b6f884a990bf9c0f62d52b38aec",
        "macos-arm64": "f03e5ae7813db62c8664176b62638e12c1413cd9d59a883bb7bfb67cbaa8c52e",
        "macos-x64": "d3141506d82572ca80ba58c007d2b4e30c59f4c89f940246a81769c6db6becb2",
        "windows-arm64": "585369aab57950065926fc96fa3f94c656dfbb28af8075acedfe70ee17a2bed0",
        "windows-x64": "2ee75e9466d293a784fdf020f60fe1309c1e0610ecf73c64f1fc09b01e5eec56",
    },
    LATEST: {
        "linux-x64": "dacb8264197a3f7fda6001285a5a506fc97ee943881261c2c3bd63c882f22e05",
        "macos-arm64": "2d802b54766741e612cead50b03ebbc8eb64dadc71eda932573d256b8a784720",
        "windows-arm64": "c2e2ec602356fe2a33325538dc58c5a0c0ae068dfd0b3874d65de933df918452",
        "windows-x64": "3ac567a63d59d9934f7b9213bfb27ba05760e1fb366f8f55c381573ec3eabfa8",
    },
}

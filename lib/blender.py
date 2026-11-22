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

# These are the SHA-256 digests of the two versions' Linux builds, which `install_blender.py` checks each download
# against. If either version changes, `python install_blender.py --digests` prints the digests Blender publishes for
# both. The new version's archive also needs uploading to Huge Menace's copy, the first of the sources it lists.
DIGESTS = {
    MINIMUM: "1188b95cc12321c770b631939f7c25a096910b6f884a990bf9c0f62d52b38aec",
    LATEST: "dacb8264197a3f7fda6001285a5a506fc97ee943881261c2c3bd63c882f22e05",
}

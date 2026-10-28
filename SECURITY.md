# Research safety

NikoZ8S studies camera firmware that controls persistent hardware. Do not test an
unreviewed package on a primary camera.

Report accidentally committed secrets, personal data, proprietary firmware or
camera-specific identifiers privately to the repository owner so they can be
removed.

Before any camera test, preserve the official updater, the unmodified firmware
package, the exact patched-package hash, the device model, the installed firmware
version and a written recovery plan. A build, CRC check or emulator boot is not a
camera acceptance result.

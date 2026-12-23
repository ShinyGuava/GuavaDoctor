# Third-party software

GuavaDoctor does not bundle or download third-party software, and it has no Python runtime
dependencies outside the standard library.

| Software | Use | License | Distributed here |
|---|---|---|---|
| [FFmpeg / FFprobe](https://ffmpeg.org/legal.html) | Required external programs, run as separate processes | LGPL-2.1-or-later or GPL, depending on the build | No |
| [Python](https://docs.python.org/3/license.html) | Runtime | PSF License | No |
| [setuptools](https://github.com/pypa/setuptools) | Build only | MIT | No |
| [pytest](https://github.com/pytest-dev/pytest) | Tests only | MIT | No |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Tests only | MIT | No |

You install FFmpeg yourself, and its license applies to your copy. If you redistribute FFmpeg together
with GuavaDoctor, check the obligations of that specific build.

The dataset samples are generated from FFmpeg's synthetic sources (`testsrc2`, `aevalsrc`). They
contain no third-party footage, music or speech.

# Known vulnerabilities

Docker Scout checked `joeeklund/babelcue:edge` on 2027-01-02 at 12:25 UTC and found: **none**. [Scan run](https://github.com/joe-eklund/babelcue/actions/runs/53297094839)


Left out, because this project has checked that they are no problem here:

- [GHSA-xmj3-9gf7-h52w](https://scout.docker.com/v/GHSA-xmj3-9gf7-h52w) in pypi/setuptools@70.3.0: pip bundles only the pkg_resources module of setuptools 70.3.0. The vulnerable file, setuptools/wheel.py, is not in the image.

Vulnerabilities that Docker has examined in its base images and found not to be a problem there are left out. This page is replaced by every scan.

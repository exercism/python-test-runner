FROM python:3.15.2-alpine3.24 AS build

COPY requirements.txt /requirements.txt

# Don't write bytecode when Python runs, and don't buffer output.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTEST_ADDOPTS="-p no:debugging"

# Pip compiles each package to bytecode as it installs it, so every run
# starts pytest and its dependencies from compiled files instead of compiling
# them from source first.
RUN --mount=type=cache,target=/root/.cache/pip pip install -r /requirements.txt

COPY . /opt/test-runner

# Compile the runner and the linter to bytecode now, so runs don't compile them. The
# checked-hash files stay valid however the file times change.
RUN python3 -m compileall -q --invalidation-mode=checked-hash /opt/test-runner/runner /opt/test-runner/bin /opt/test-runner/python_linter

# Run pytest once on a dummy test so it caches its assertion-rewritten copies
# of the installed plugins (such as pytest-subtests), which compileall can't make.
# This step unsets PYTHONDONTWRITEBYTECODE, because pytest needs it unset to
# write those files.
RUN mkdir /tmp/warm && echo "def test_x(): assert True" > /tmp/warm/test_warm.py \
 && PYTHONDONTWRITEBYTECODE= python3 -m pytest --collect-only -p no:cacheprovider /tmp/warm && rm -rf /tmp/warm

# Remove the parts of Python that the runner never uses: pip, the C headers,
# IDLE, tkinter, turtledemo and the help topics.
RUN cd /usr/local/lib/python3.15 \
 && rm -rf ensurepip idlelib pydoc_data tkinter lib-dynload/_tkinter.* turtledemo config-3.15-* \
    site-packages/pip site-packages/pip-*.dist-info \
 && rm -rf /usr/local/include /usr/local/bin/pip* /usr/local/bin/idle*

# Copy the files into a fresh image. Deleting files in a layer above the base
# image doesn't make the image smaller.
FROM scratch

COPY --from=build / /

# A scratch image starts with no settings, so set the base image's and ours again.
# PYTEST_ADDOPTS turns off pytest plugins that the runner and the track's tests don't use.
# This removes the debugging (pdb), cache, JUnit XML, pastebin, tmpdir/tmp_path,
# monkeypatch, recwarn, logging (caplog), warnings and faulthandler plugins, among others.
# If an exercise's tests need one of those fixtures, take its -p no: entry out.
ENV PATH=/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C.UTF-8 PYTHON_VERSION=3.15.2 \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PYTEST_ADDOPTS="-p no:debugging -p no:cacheprovider -p no:junitxml -p no:pastebin -p no:tmpdir -p no:monkeypatch -p no:recwarn -p no:setuponly -p no:setupplan -p no:unraisableexception -p no:threadexception -p no:warnings -p no:logging -p no:faulthandler -p no:reports"

WORKDIR /opt/test-runner

ENTRYPOINT ["sh", "/opt/test-runner/bin/run.sh"]

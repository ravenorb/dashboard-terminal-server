FROM debian:trixie-slim
ENV LANG=C.UTF-8 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates chromium chromium-sandbox dbus-x11 fonts-liberation fonts-noto-color-emoji \
    openbox openssl passwd python3 python3-aiohttp python3-psutil tini util-linux \
    x11-xserver-utils xauth xorgxrdp xrdp xserver-xorg-core \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system terminals && mkdir -p /etc/chromium/policies/managed \
    && rm -f /etc/xrdp/rsakeys.ini /etc/xrdp/key.pem /etc/xrdp/cert.pem
COPY etc/xrdp.ini etc/sesman.ini /etc/xrdp/
COPY etc/pam /etc/pam.d/xrdp-sesman
COPY etc/policy.json /etc/chromium/policies/managed/terminal.json
COPY etc/openbox.xml /etc/xdg/openbox/terminal.xml
COPY app/ /opt/dts/
RUN chmod 755 /opt/dts/startwm && python3 -m compileall -q /opt/dts
WORKDIR /opt/dts
EXPOSE 3389
ENTRYPOINT ["/usr/bin/setpriv","--bounding-set=-sys_admin","/usr/bin/tini","--"]
CMD ["python3","-E","/opt/dts/server.py"]

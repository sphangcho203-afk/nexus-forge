# Termux

Install required system packages:

```bash
pkg update
pkg install python git clang unzip
```

Install NEXUS from its extracted directory:

```bash
chmod +x install-termux.sh
./install-termux.sh
source ~/.nexus/venv/bin/activate
nexus
```

The alpha.12 installer stages and validates a versioned runtime before switching the active launcher. The interface uses a bounded compact renderer on narrow or short terminals, so it does not fabricate a wider screen and trigger wrapping.

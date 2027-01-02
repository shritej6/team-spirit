# Security

## Report a fault
Do not open a public issue for a security fault. On GitHub, open the tab **Security** of this repository and choose **Report a vulnerability**. Only the maintainers can read the report.

Please say which commit you used, what you did, and what happened. Do not send keys or data of customers.

## Supported versions
Only the newest commit of `main` gets repairs.

## What to know before you use it
- This is a prototype. Do not use it on a server that customers depend on.
- The shield changes the memory of a running nginx, and needs root to do so. It refuses versions that it does not know.
- A saved machine holds all that was in its memory, also private keys. Protect the saved points and the disks like the server itself.
- The quantum device is a simulation. Do not use its answers as random numbers for encryption.
- The quantum-safe algorithm comes from [liboqs](https://github.com/open-quantum-safe/liboqs). Read its own notes on use in production.

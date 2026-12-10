# Network test fixtures

`test-only-cert.pem` and `test-only-key.pem` are test-only material for local
loopback tests. The private key is public and serves no production purpose.

They were generated for KestrelUI using the system OpenSSL command.

```sh
openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 3650 \
    -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1,IP:::1' \
    -keyout tests/network/test-only-key.pem -out tests/network/test-only-cert.pem
```

The standard test suite uses no Internet endpoints. The multicast and
directed broadcast scenarios specify the loopback interface. Run the optional
`oracle_probe.py` script twice, once with KestrelUI's development interpreter
and argument `kestrelui` and once with the isolated PyQt5 interpreter and
argument `PyQt5`. Compare the JSON outputs for TCP, HTTP and error scenarios.

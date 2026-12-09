# Vendored JavaScript — pinned versions

These files are third-party libraries copied into the repo (no package
manager). This file is the pin record: the version of each file, where
the version was read from, and the file's SHA-256. If a file's hash no
longer matches, the file changed outside a recorded upgrade — treat it
as unreviewed code. To upgrade: replace the file, update this table in
the same commit, and say the new version in the commit message.

Versions were read from the files themselves on 2026-12-08 (in-file
banners / version assignments), never guessed.

| File | Library | Version | Version evidence |
|---|---|---|---|
| axios.js | axios | 1.7.2 | in-file banner "Axios v1.7.2" |
| pubnub.js | PubNub JS SDK | 3.7.23 | in-file banner "Version: 3.7.23" |
| sip.js | SIP.js | 0.7.7 | in-file banner "version 0.7.7" |
| ringcentral.js | RingCentral JS SDK | 2.0.6 | `SDK.version = '2.0.6'` |
| ringcentral-web-phone.js | RingCentral Web Phone | 0.4.1 | `WebPhone.version = '0.4.1'` |
| lightbox-plus-jquery.min.js | Lightbox + bundled jQuery | Lightbox 2.10.0 / jQuery 3.2.1 | in-file banners "Lightbox v2.10.0", jQuery "v3.2.1" |
| jquery.slidemenu.js | jQuery SlideMenu (Nathaniel Lord, 2014) | unversioned upstream | no version exists; hash is the pin |
| promise.js | es6-promise polyfill | unversioned in file | banner names the project only; hash is the pin |
| fetch.js | whatwg-fetch polyfill | unversioned in file | no banner; hash is the pin |

Not third-party: `audio_field.js` and `index.js` are this module's own
code (Odoo module widget + RingCentral bootstrap) — versioned with the
module, listed below only so the hash census covers the whole folder.

## SHA-256 (2026-12-08)

```
0be417443fd6eb4d7a4e16c8cca6157ac625ea05bd3bbc4d51e58f0ac0a36e8e  audio_field.js
8b5862e27e4467f1134afe998b2d591fd25bcdd75dec7969f502193ba160f2a2  axios.js
c71326393e04946955d8f80ca05452d1713570bd67f98a68bcb3a1feab174705  fetch.js
8c880dfbd17bbcffdfed1f31c015c97a4f22b3ad04139ee431030066b7c8653e  index.js
7d84d96c26fc887e5822bd7ce2269fe6bb8849e5bfa04ddc00e9dd6f66ba0e44  jquery.slidemenu.js
81baac0700556746cd054638239ad3eb246131b07dae8383a2fd1cf2a13888d1  lightbox-plus-jquery.min.js
b088af6e4845d9fe4c946ae1af585903aaaf52a2c4f1baf9fc63c07f44c8399b  promise.js
9b543ddabc8be9d492b2360e62fa128d149cfd2bb71c6e25075c88bbd05cbbb8  pubnub.js
d0546aaba8fdb27747dd79002f9b9593bacbe957ca287e6b77175e51e1d89444  ringcentral-web-phone.js
97b43d694aa7857fe9841ace51f6462fe296c070b4fde2aca4c081b3360bf6ae  ringcentral.js
35c2b1040f986615ed502f07a9b0f2196979b0ad43d54a6a94f95072b0d2217b  sip.js
```

Verify with: `sha256sum -c` against this list from inside the folder
(any FAILED line = a vendored file changed without a pin update).

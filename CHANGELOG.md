# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html). While
pre-1.0 (`0.y.z`), breaking changes bump the **minor** version and everything else the
**patch**. From here on, releases are maintained automatically by
[release-please](https://github.com/googleapis/release-please) from Conventional Commit
PR titles — edit entries by editing the open release PR, not this file directly.

## [0.2.32](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.31...v0.2.32) (2027-01-02)


### Features

* bundle EPA's water system boundaries instead of calling its live service ([#381](https://github.com/compbiolover/housing-nutrition-label/issues/381)) ([fe38015](https://github.com/compbiolover/housing-nutrition-label/commit/fe38015d54ad66bea118bb297c599cae83e6aa79))
* **noise:** read roads and railroads from bundled Census TIGER/Line data ([#378](https://github.com/compbiolover/housing-nutrition-label/issues/378)) ([f6f9c92](https://github.com/compbiolover/housing-nutrition-label/commit/f6f9c923878963f99bb96ee4d0656c8b90fba4b8))


### Code Refactoring

* **assessor:** drop the unused county lookup from the multi-county adapters ([#380](https://github.com/compbiolover/housing-nutrition-label/issues/380)) ([3b3a2a2](https://github.com/compbiolover/housing-nutrition-label/commit/3b3a2a25e667441c7b48680ae88e515bcd869874))

## [0.2.31](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.30...v0.2.31) (2027-01-02)


### Bug Fixes

* **api:** fail fast on a slow upstream and leave time for its retry ([#376](https://github.com/compbiolover/housing-nutrition-label/issues/376)) ([7c5c6ff](https://github.com/compbiolover/housing-nutrition-label/commit/7c5c6ffefc3156130f2854eb8ec921c2a123ee11))

## [0.2.30](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.29...v0.2.30) (2027-01-01)


### Features

* **durability:** rename to Expected Remaining Life and let poor condition limit it ([#374](https://github.com/compbiolover/housing-nutrition-label/issues/374)) ([9067880](https://github.com/compbiolover/housing-nutrition-label/commit/9067880a1ff8044592f21bc602471f687ea21fee))
* **energy:** score air leakage, and show a guessed Building grade as a range ([#372](https://github.com/compbiolover/housing-nutrition-label/issues/372)) ([caa3746](https://github.com/compbiolover/housing-nutrition-label/commit/caa3746c4d92dd33ab40961ea941c486aa8a6726))
* **structure:** read building details from the 2026 NSI release ([#375](https://github.com/compbiolover/housing-nutrition-label/issues/375)) ([846e02a](https://github.com/compbiolover/housing-nutrition-label/commit/846e02a669f6ad2cb656270f955569ead7bafea4))

## [0.2.29](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.28...v0.2.29) (2026-12-31)


### Features

* **label:** fold the label so each grade opens onto its own scores ([#369](https://github.com/compbiolover/housing-nutrition-label/issues/369)) ([ee93978](https://github.com/compbiolover/housing-nutrition-label/commit/ee939782a7a95da642ceca4fb86059183d61c719))

## [0.2.28](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.27...v0.2.28) (2026-12-30)


### Features

* **assessor:** search for county sources and add five counties, 0.99M homes ([#367](https://github.com/compbiolover/housing-nutrition-label/issues/367)) ([23de2ad](https://github.com/compbiolover/housing-nutrition-label/commit/23de2ad575e0859dd17b4378b24feef5e0db7d8e))

## [0.2.27](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.26...v0.2.27) (2026-12-30)


### Features

* **assessor:** add Santa Clara County, CA (San Jose), 0.70M homes ([#364](https://github.com/compbiolover/housing-nutrition-label/issues/364)) ([bb77195](https://github.com/compbiolover/housing-nutrition-label/commit/bb77195dc507b973c50570722b66a22b9869e6ad))
* **structure:** read building details from the 2022 NSI release ([#366](https://github.com/compbiolover/housing-nutrition-label/issues/366)) ([176b4c8](https://github.com/compbiolover/housing-nutrition-label/commit/176b4c81979d3679a1eb4a8beec41709fee56107))

## [0.2.26](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.25...v0.2.26) (2026-12-30)


### Features

* **site:** redraw the site icons as a small street ([#363](https://github.com/compbiolover/housing-nutrition-label/issues/363)) ([2b4d628](https://github.com/compbiolover/housing-nutrition-label/commit/2b4d6283a3203ea72b44d88bb7d81afd903ae6f4))


### Bug Fixes

* **api:** refuse impossible inputs, share one scoring path, and consolidate duplicated code ([#360](https://github.com/compbiolover/housing-nutrition-label/issues/360)) ([a80d560](https://github.com/compbiolover/housing-nutrition-label/commit/a80d560f5c3081f73c6feb5e08e4f3dedc530ad2))
* **site:** steady the score page, add link previews, and close accessibility gaps ([#362](https://github.com/compbiolover/housing-nutrition-label/issues/362)) ([905ef0e](https://github.com/compbiolover/housing-nutrition-label/commit/905ef0e6b2c4f0e58fd8291ba2ee2bb58c1d3507))

## [0.2.25](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.24...v0.2.25) (2026-12-30)


### Bug Fixes

* **label:** say when the building lookup is down, and stop refusing apartments ([#358](https://github.com/compbiolover/housing-nutrition-label/issues/358)) ([8174f00](https://github.com/compbiolover/housing-nutrition-label/commit/8174f00398a8c3fbcb30c64f664d1108e8903eb7))

## [0.2.24](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.23...v0.2.24) (2026-12-30)


### Features

* **site:** make the score page the home page's street, lit by the score ([#355](https://github.com/compbiolover/housing-nutrition-label/issues/355)) ([97b21ad](https://github.com/compbiolover/housing-nutrition-label/commit/97b21adb6bcf25a130957757b8ad5b3cddd5cec0))
* **svg:** draw the saved sheet in the new label style ([#357](https://github.com/compbiolover/housing-nutrition-label/issues/357)) ([eade7bb](https://github.com/compbiolover/housing-nutrition-label/commit/eade7bb9b7a2e300ff7dee321c1320d240ba14af))

## [0.2.23](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.22...v0.2.23) (2026-12-30)


### Performance Improvements

* bundle the USGS seismic map and look up the point before the county ([#353](https://github.com/compbiolover/housing-nutrition-label/issues/353)) ([dd6fa91](https://github.com/compbiolover/housing-nutrition-label/commit/dd6fa910b766b8723fce8a41172e2cc48bc88c29))
* stop re-asking services that are down, and start scoring at the pick ([#352](https://github.com/compbiolover/housing-nutrition-label/issues/352)) ([b525e4c](https://github.com/compbiolover/housing-nutrition-label/commit/b525e4cb3bfb9a422ca6291b0ea92dc496abb1d1))

## [0.2.22](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.21...v0.2.22) (2026-12-30)


### Features

* **site:** redesign the label as a nutrition-facts panel ([#348](https://github.com/compbiolover/housing-nutrition-label/issues/348)) ([fb1671b](https://github.com/compbiolover/housing-nutrition-label/commit/fb1671b6fa2bfe54696a40f206443d4220724d00))
* **site:** redesign the whole site as a painted street ([#350](https://github.com/compbiolover/housing-nutrition-label/issues/350)) ([ce370c1](https://github.com/compbiolover/housing-nutrition-label/commit/ce370c1fb0a786562d0979ed8f6a86c5bc54fd3c))

## [0.2.21](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.20...v0.2.21) (2026-12-30)


### Bug Fixes

* refuse impossible values, score edits together, and clarify data quality ([#346](https://github.com/compbiolover/housing-nutrition-label/issues/346)) ([c0a750f](https://github.com/compbiolover/housing-nutrition-label/commit/c0a750f4755b212163b57192164508fb8a186e16))

## [0.2.20](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.19...v0.2.20) (2026-12-30)


### Bug Fixes

* **site:** make the label page lead with the tool and say only what's true ([#344](https://github.com/compbiolover/housing-nutrition-label/issues/344)) ([1d81929](https://github.com/compbiolover/housing-nutrition-label/commit/1d819297cd895191197a899829c7757299344302))

## [0.2.19](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.18...v0.2.19) (2026-10-11)


### Features

* **site:** collapse the label page's methodology note behind a toggle ([#335](https://github.com/compbiolover/housing-nutrition-label/issues/335)) ([b83617a](https://github.com/compbiolover/housing-nutrition-label/commit/b83617a915d527a7dc9d740edf49dcafad4e1e26))

## [0.2.18](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.17...v0.2.18) (2026-10-05)


### Features

* **accuracy:** measure every adapter against its own source ([#332](https://github.com/compbiolover/housing-nutrition-label/issues/332)) ([d9cc150](https://github.com/compbiolover/housing-nutrition-label/commit/d9cc15027e36d7c2fd53783cd7f39856a9e9c2b0))
* **assessor:** push national coverage past 40% ([#330](https://github.com/compbiolover/housing-nutrition-label/issues/330)) ([14626d9](https://github.com/compbiolover/housing-nutrition-label/commit/14626d9ec1ba2f261c2a92dde64996aeba07fbad))


### Bug Fixes

* **coverage:** lay out the map tooltip and keep it on screen ([#333](https://github.com/compbiolover/housing-nutrition-label/issues/333)) ([5232565](https://github.com/compbiolover/housing-nutrition-label/commit/52325655f346f735aed9a6fe57fa8d8e68cb3ca8))

## [0.2.17](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.16...v0.2.17) (2026-10-03)


### Features

* **assessor:** cover the ten most populous states where open data allows ([#328](https://github.com/compbiolover/housing-nutrition-label/issues/328)) ([d151175](https://github.com/compbiolover/housing-nutrition-label/commit/d151175608a6079f6c8d0043166ce9bf30921c8b))


### Bug Fixes

* write US English throughout, including the coverage page's "Stories" ([#327](https://github.com/compbiolover/housing-nutrition-label/issues/327)) ([5ab2c4c](https://github.com/compbiolover/housing-nutrition-label/commit/5ab2c4cbf73076859718e9634250eea0e251d4cd))

## [0.2.16](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.15...v0.2.16) (2026-10-03)


### Features

* **assessor:** add the eight planned adapters, and a coverage page ([#325](https://github.com/compbiolover/housing-nutrition-label/issues/325)) ([af1aed0](https://github.com/compbiolover/housing-nutrition-label/commit/af1aed060d6b18c61af18965b2a0da9e57dc0ed7))
* **assessor:** switch the adapters on in production, and plan the next ones ([#322](https://github.com/compbiolover/housing-nutrition-label/issues/322)) ([6506428](https://github.com/compbiolover/housing-nutrition-label/commit/6506428a7c9b3d5b3300b6bc66934ef154d88927))


### Code Refactoring

* **assessor:** one shared set of address spellings, one parcel request ([#326](https://github.com/compbiolover/housing-nutrition-label/issues/326)) ([21c0976](https://github.com/compbiolover/housing-nutrition-label/commit/21c09763a5dce07d07eedef6c4d527209371781b))


### Performance Improvements

* ask a label's upstreams at the same time, and start scoring at the pick ([#324](https://github.com/compbiolover/housing-nutrition-label/issues/324)) ([abe5ce3](https://github.com/compbiolover/housing-nutrition-label/commit/abe5ce3fe7754038cd7b2df68dd2cce5ff0207d0))

## [0.2.15](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.14...v0.2.15) (2026-09-01)


### Features

* **assessor:** add the Connecticut statewide adapter, all 169 municipalities ([#318](https://github.com/compbiolover/housing-nutrition-label/issues/318)) ([b5a270c](https://github.com/compbiolover/housing-nutrition-label/commit/b5a270ceb7fa419c71889e6a0cc0c629aabdc86d))


### Bug Fixes

* **durability:** score colonial homes on their age instead of exempting them ([#320](https://github.com/compbiolover/housing-nutrition-label/issues/320)) ([7b78104](https://github.com/compbiolover/housing-nutrition-label/commit/7b78104fe851e333a04a0bdbf506c019bbe3573a))

## [0.2.14](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.13...v0.2.14) (2026-09-01)


### Performance Improvements

* reuse upstream connections, and drop the unreachable heating branches ([#316](https://github.com/compbiolover/housing-nutrition-label/issues/316)) ([5e82684](https://github.com/compbiolover/housing-nutrition-label/commit/5e826847246185fa8006b69b83b957bcb3a8d50e))

## [0.2.13](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.12...v0.2.13) (2026-08-31)


### Bug Fixes

* security and correctness findings, and remove offline batch scoring ([#315](https://github.com/compbiolover/housing-nutrition-label/issues/315)) ([1d9e6a9](https://github.com/compbiolover/housing-nutrition-label/commit/1d9e6a93ebe9fc3327f926a581479ec761ae8a6a))


### Code Refactoring

* remove pilot-era dead code and score labels in a dict ([#313](https://github.com/compbiolover/housing-nutrition-label/issues/313)) ([f6e8fc5](https://github.com/compbiolover/housing-nutrition-label/commit/f6e8fc5f56f65503ad70bdbc2ebe40dc705c7300))

## [0.2.12](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.11...v0.2.12) (2026-08-28)


### Features

* **assessor:** add the Florida statewide adapter, all 67 counties ([#311](https://github.com/compbiolover/housing-nutrition-label/issues/311)) ([e65fa39](https://github.com/compbiolover/housing-nutrition-label/commit/e65fa39b95aa8f6839709aaac8ddba9a8554b8a7))

## [0.2.11](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.10...v0.2.11) (2026-08-27)


### Features

* **accuracy:** draw the sample randomly, and publish what the number can claim ([#309](https://github.com/compbiolover/housing-nutrition-label/issues/309)) ([4bb2220](https://github.com/compbiolover/housing-nutrition-label/commit/4bb22202f69245b8242c6f077e250b6718de5456))
* **accuracy:** measure the condominium path, re-measure Cook, drop the legacy key ([#308](https://github.com/compbiolover/housing-nutrition-label/issues/308)) ([f8167af](https://github.com/compbiolover/housing-nutrition-label/commit/f8167af2278c1ec85ce7d67c071f5268d457b426))
* **accuracy:** re-measure condominiums under the 8-second ceiling ([#310](https://github.com/compbiolover/housing-nutrition-label/issues/310)) ([41a9bad](https://github.com/compbiolover/housing-nutrition-label/commit/41a9badb655f029537f1ea0c83b5074c0d1007d4))
* **assessor:** reach DC condominiums, and fix the street type the quadrant hid ([#306](https://github.com/compbiolover/housing-nutrition-label/issues/306)) ([c825e98](https://github.com/compbiolover/housing-nutrition-label/commit/c825e98e9bb095964a0c0b9c91f0fb6811d50317))

## [0.2.10](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.9...v0.2.10) (2026-08-25)


### Features

* **accuracy:** measure the second adapter, not just the first ([#305](https://github.com/compbiolover/housing-nutrition-label/issues/305)) ([f7dce53](https://github.com/compbiolover/housing-nutrition-label/commit/f7dce5385dea507ed7faa2c3a3df0ebd1a0223fa))
* **accuracy:** observed county assessor records and a measured accuracy harness ([#302](https://github.com/compbiolover/housing-nutrition-label/issues/302)) ([b25e51b](https://github.com/compbiolover/housing-nutrition-label/commit/b25e51bffd86ae47f681006a38b0a5ef1042e074))
* confidence answers to the measurement, and a second assessor adapter ([#304](https://github.com/compbiolover/housing-nutrition-label/issues/304)) ([895d9b8](https://github.com/compbiolover/housing-nutrition-label/commit/895d9b8345342f6f65790f8aa93843b115c0cf4e))

## [0.2.9](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.8...v0.2.9) (2026-08-23)


### Features

* **label:** stop paying for a slow dataset, and return the label without it ([#300](https://github.com/compbiolover/housing-nutrition-label/issues/300)) ([f0cbdc3](https://github.com/compbiolover/housing-nutrition-label/commit/f0cbdc37e3d8f73b1bc90cf772a319c8e414cc2d))

## [0.2.8](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.7...v0.2.8) (2026-08-23)


### Features

* **label:** say whether the unknown year built actually matters here ([#299](https://github.com/compbiolover/housing-nutrition-label/issues/299)) ([970ee0f](https://github.com/compbiolover/housing-nutrition-label/commit/970ee0f0550b86c58b26ea0db78de8c727a1f793))
* **label:** stop guessing the year built from a tract median alone ([#297](https://github.com/compbiolover/housing-nutrition-label/issues/297)) ([f26d41f](https://github.com/compbiolover/housing-nutrition-label/commit/f26d41f583c7f71f8c63a9213f65b7618f86b599))

## [0.2.7](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.6...v0.2.7) (2026-08-23)


### Bug Fixes

* **label:** stop the spinner running forever, and name the upstream that hung ([#295](https://github.com/compbiolover/housing-nutrition-label/issues/295)) ([5a665c8](https://github.com/compbiolover/housing-nutrition-label/commit/5a665c87aec99d7a015367f29af42904c109a970))

## [0.2.6](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.5...v0.2.6) (2026-08-23)


### Features

* **label:** move Print / Save as SVG up to the form, disabled until there is a label ([#293](https://github.com/compbiolover/housing-nutrition-label/issues/293)) ([a5d12aa](https://github.com/compbiolover/housing-nutrition-label/commit/a5d12aaa98bc19284b17e1d8f768b7c9b6f935c2))

## [0.2.5](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.4...v0.2.5) (2026-08-22)


### Features

* **label:** take the label off the screen — print it, or save the page ([#291](https://github.com/compbiolover/housing-nutrition-label/issues/291)) ([cc55b84](https://github.com/compbiolover/housing-nutrition-label/commit/cc55b841c5581d7368c24299402423833fa528cc))

## [0.2.4](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.3...v0.2.4) (2026-08-12)


### Features

* **legal:** say what the label isn't, everywhere it's read ([#289](https://github.com/compbiolover/housing-nutrition-label/issues/289)) ([6a82c78](https://github.com/compbiolover/housing-nutrition-label/commit/6a82c78dcb57bfbef6d027d4671705b18f6819d6))

## [0.2.3](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.2...v0.2.3) (2026-08-09)


### Features

* **api:** tell callers apart, so the free tier can have an edge ([#287](https://github.com/compbiolover/housing-nutrition-label/issues/287)) ([795249a](https://github.com/compbiolover/housing-nutrition-label/commit/795249aa78a5c15737937fcf7968479b96ecaa8a))
* **badge:** put the label on somebody else's page ([#288](https://github.com/compbiolover/housing-nutrition-label/issues/288)) ([8512b4b](https://github.com/compbiolover/housing-nutrition-label/commit/8512b4b5005621bee691c453e3ab0d9d5bd93dfa))


### Bug Fixes

* **docs:** stop the idle prompt restating the form above it ([#285](https://github.com/compbiolover/housing-nutrition-label/issues/285)) ([b96cf0e](https://github.com/compbiolover/housing-nutrition-label/commit/b96cf0eb9ec9bcccd7714713da8de52131d0d751))

## [0.2.2](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.1...v0.2.2) (2026-08-09)


### Features

* **batch:** cache geocode results so a re-run asks only about new addresses ([#282](https://github.com/compbiolover/housing-nutrition-label/issues/282)) ([31d94ea](https://github.com/compbiolover/housing-nutrition-label/commit/31d94ea9238fe0943d4aab30ba2a3df3585d4ef9))
* **batch:** geocode a book of addresses in bulk, 10k per request ([#280](https://github.com/compbiolover/housing-nutrition-label/issues/280)) ([1fcd726](https://github.com/compbiolover/housing-nutrition-label/commit/1fcd726e057a062e465b0925c6c6ccbe2accaa6a))
* **batch:** report when a Building grade came from defaults, plus --jobs and --resume ([#283](https://github.com/compbiolover/housing-nutrition-label/issues/283)) ([d3d7346](https://github.com/compbiolover/housing-nutrition-label/commit/d3d7346b7d6b6c9461fb1c93739ebe0f879ea56c))

## [0.2.1](https://github.com/compbiolover/housing-nutrition-label/compare/v0.2.0...v0.2.1) (2026-08-09)


### Features

* **batch:** score a whole portfolio in one pass, with no network ([#278](https://github.com/compbiolover/housing-nutrition-label/issues/278)) ([e5c222f](https://github.com/compbiolover/housing-nutrition-label/commit/e5c222f38cfbcf994b9441173d0484793d237c2b))

## [0.2.0](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.82...v0.2.0) (2026-08-09)


### ⚠ BREAKING CHANGES

* relicense to PolyForm Shield 1.0.0 ([#275](https://github.com/compbiolover/housing-nutrition-label/issues/275))

### Miscellaneous Chores

* relicense to PolyForm Shield 1.0.0 ([#275](https://github.com/compbiolover/housing-nutrition-label/issues/275)) ([c7ab1a2](https://github.com/compbiolover/housing-nutrition-label/commit/c7ab1a29bbc13adec83c1059e030372b4072b082))

## [0.1.82](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.81...v0.1.82) (2026-08-08)


### Features

* **timeline:** score how an address moves through time, on a fixed scale ([#274](https://github.com/compbiolover/housing-nutrition-label/issues/274)) ([5f25569](https://github.com/compbiolover/housing-nutrition-label/commit/5f255697447cae9e9ffa1a3727ad6ee2af641164))


### Performance Improvements

* **api:** decode the datasets at boot, and declare the plan we're actually on ([#272](https://github.com/compbiolover/housing-nutrition-label/issues/272)) ([5fa3a4a](https://github.com/compbiolover/housing-nutrition-label/commit/5fa3a4afc69bab6d571302c7704ee05abf8a4106))

## [0.1.81](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.80...v0.1.81) (2026-08-08)


### Performance Improvements

* **density:** stop re-resolving the parcel, and take /presets off the click ([#270](https://github.com/compbiolover/housing-nutrition-label/issues/270)) ([639a443](https://github.com/compbiolover/housing-nutrition-label/commit/639a4430e8feff8930475ca1967f7cefcf915186))

## [0.1.80](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.79...v0.1.80) (2026-08-07)


### Features

* **widget:** add a "What-if build + denser" view that sweeps a chosen build ([#268](https://github.com/compbiolover/housing-nutrition-label/issues/268)) ([2221458](https://github.com/compbiolover/housing-nutrition-label/commit/22214582baf2cb58d94598ea136e0e35c504dfae))

## [0.1.79](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.78...v0.1.79) (2026-08-04)


### Features

* **label:** show the two headline grades on the card ([#266](https://github.com/compbiolover/housing-nutrition-label/issues/266)) ([216757c](https://github.com/compbiolover/housing-nutrition-label/commit/216757c2959f096b12b7901fe3b8e66c46806047))


### Bug Fixes

* **label:** rank the building axis too, so the two grades match ([#265](https://github.com/compbiolover/housing-nutrition-label/issues/265)) ([3e550b8](https://github.com/compbiolover/housing-nutrition-label/commit/3e550b82fb43c068bc7373b36e87caae3e9be24f))

## [0.1.78](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.77...v0.1.78) (2026-08-04)


### Features

* **label:** grade the building and the site separately ([#261](https://github.com/compbiolover/housing-nutrition-label/issues/261)) ([b0a9e72](https://github.com/compbiolover/housing-nutrition-label/commit/b0a9e72cf29c5d597331005a45cd50407f1d0439))
* **resilience:** split it into a site leg and a building leg ([#264](https://github.com/compbiolover/housing-nutrition-label/issues/264)) ([460bd7e](https://github.com/compbiolover/housing-nutrition-label/commit/460bd7ea6a695a8ba9db4f53b18b001d31ddc4cd))


### Bug Fixes

* **label:** calibrate the site grade, and average the right column ([#263](https://github.com/compbiolover/housing-nutrition-label/issues/263)) ([02d3598](https://github.com/compbiolover/housing-nutrition-label/commit/02d3598a9472b7fc4b22f816ce7bfc5155ed52eb))

## [0.1.77](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.76...v0.1.77) (2026-08-04)


### Features

* **solar:** query PVGIS at the parcel instead of the county's centroid ([#255](https://github.com/compbiolover/housing-nutrition-label/issues/255)) ([fe5913d](https://github.com/compbiolover/housing-nutrition-label/commit/fe5913d326137fa455517ecc69c58b8bad6e7350))


### Bug Fixes

* **climate:** weight the breakpoints by households, and take them at the tract ([#258](https://github.com/compbiolover/housing-nutrition-label/issues/258)) ([1d63a67](https://github.com/compbiolover/housing-nutrition-label/commit/1d63a6788935a46902de4f53019a4301575d12ea))
* **health:** say why Health Impact is missing in KY and PA ([#259](https://github.com/compbiolover/housing-nutrition-label/issues/259)) ([19fabbc](https://github.com/compbiolover/housing-nutrition-label/commit/19fabbc8ab6a60db7257e582e65b7b14bf8e0332))
* **solar:** weight the percentile curve by households, not by counties ([#257](https://github.com/compbiolover/housing-nutrition-label/issues/257)) ([9697ae3](https://github.com/compbiolover/housing-nutrition-label/commit/9697ae3c08b463497c2c06f2606a74ca60080d1e))

## [0.1.76](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.75...v0.1.76) (2026-08-03)


### Features

* **air-quality:** score radon for the building, not just the rock under it ([#252](https://github.com/compbiolover/housing-nutrition-label/issues/252)) ([5e2fa21](https://github.com/compbiolover/housing-nutrition-label/commit/5e2fa21df9c75546ed75cfd3c1421f670ff57298))
* **noise:** refine tract noise exposure to the parcel using nearby noise sources ([#253](https://github.com/compbiolover/housing-nutrition-label/issues/253)) ([622f2ab](https://github.com/compbiolover/housing-nutrition-label/commit/622f2ab9b8360f23fd3bec2fb9b6479c65403539))


### Bug Fixes

* **infrastructure:** stop counting ruralness twice, and put off-network homes in the yardstick ([#251](https://github.com/compbiolover/housing-nutrition-label/issues/251)) ([5a1dc64](https://github.com/compbiolover/housing-nutrition-label/commit/5a1dc64987d5b1405a021878a6425e13eed28240))

## [0.1.75](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.74...v0.1.75) (2026-08-03)


### Features

* **infrastructure:** detect incorporated municipalities, stop billing them to everyone ([#248](https://github.com/compbiolover/housing-nutrition-label/issues/248)) ([d6fae73](https://github.com/compbiolover/housing-nutrition-label/commit/d6fae7362da9056d8ac629b5f16ef9789fe48d91))
* **infrastructure:** give the cost model a rural end, and the yardstick rural homes ([#247](https://github.com/compbiolover/housing-nutrition-label/issues/247)) ([75b6c15](https://github.com/compbiolover/housing-nutrition-label/commit/75b6c158c8f95ded67a3b06562b6886191d3ebca))
* **scoring:** add steel walls and private well/septic as first-class inputs ([#246](https://github.com/compbiolover/housing-nutrition-label/issues/246)) ([36c0dae](https://github.com/compbiolover/housing-nutrition-label/commit/36c0dae5ab2334b758b70f70c91566de2e3c1ad7))
* **water:** join a parcel to its water system, and stop calling a tract median a year built ([#249](https://github.com/compbiolover/housing-nutrition-label/issues/249)) ([c5b61be](https://github.com/compbiolover/housing-nutrition-label/commit/c5b61be5e72b8408497139ebd05a32986e540582))
* **water:** score the system that serves the home, not the county around it ([#250](https://github.com/compbiolover/housing-nutrition-label/issues/250)) ([2eedfda](https://github.com/compbiolover/housing-nutrition-label/commit/2eedfda6aa6e0e8ceb6b8eaa696b62eecee37da7))


### Bug Fixes

* **screen:** let a Residential footprint outvote an NSI non-residential class ([#244](https://github.com/compbiolover/housing-nutrition-label/issues/244)) ([45a3f69](https://github.com/compbiolover/housing-nutrition-label/commit/45a3f69167e4c9d8b2efe299c9f3b7f2e6b29ca7))

## [0.1.74](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.73...v0.1.74) (2026-08-02)


### Bug Fixes

* **infrastructure:** measure the owner's school tax in Texas instead of estimating it ([#242](https://github.com/compbiolover/housing-nutrition-label/issues/242)) ([ec6c347](https://github.com/compbiolover/housing-nutrition-label/commit/ec6c34705a01021797cf2b41a75d846f898e5f09))

## [0.1.73](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.72...v0.1.73) (2026-08-02)


### Features

* **assessment:** enable property-tax classification nationally ([#229](https://github.com/compbiolover/housing-nutrition-label/issues/229)) ([dff351c](https://github.com/compbiolover/housing-nutrition-label/commit/dff351ca37abc3a24fa0e725c8fdb28454e4beab))
* **assessment:** encode East North Central classification rules ([#236](https://github.com/compbiolover/housing-nutrition-label/issues/236)) ([7266083](https://github.com/compbiolover/housing-nutrition-label/commit/72660833f5d8d427b4c04a4cf374f3167f2a037a))
* **assessment:** encode East South Central classification rules ([#231](https://github.com/compbiolover/housing-nutrition-label/issues/231)) ([ab9f3d0](https://github.com/compbiolover/housing-nutrition-label/commit/ab9f3d067a781db57a563d9669504a39a25d7eec))
* **assessment:** encode Middle Atlantic, including New York City ([#234](https://github.com/compbiolover/housing-nutrition-label/issues/234)) ([2466a20](https://github.com/compbiolover/housing-nutrition-label/commit/2466a203d39e70c398bae1c74e1e539d5365a884))
* **assessment:** encode Mountain classification rules ([#240](https://github.com/compbiolover/housing-nutrition-label/issues/240)) ([e2402ee](https://github.com/compbiolover/housing-nutrition-label/commit/e2402ee711dfa1cd62de6d0afe67c260cf5503ce))
* **assessment:** encode New England classification rules ([#238](https://github.com/compbiolover/housing-nutrition-label/issues/238)) ([3b248b8](https://github.com/compbiolover/housing-nutrition-label/commit/3b248b898ab1c09051bd7dd520a1a4c4f61866c7))
* **assessment:** encode Pacific classification rules ([#241](https://github.com/compbiolover/housing-nutrition-label/issues/241)) ([5b4bfa2](https://github.com/compbiolover/housing-nutrition-label/commit/5b4bfa213698b9b3dbbc59892243985788bd6ae2))
* **assessment:** encode South Atlantic classification rules ([#232](https://github.com/compbiolover/housing-nutrition-label/issues/232)) ([7bec0af](https://github.com/compbiolover/housing-nutrition-label/commit/7bec0af5db3cff158e9d77e4642fecf0a8353084))
* **assessment:** encode West North Central classification rules ([#239](https://github.com/compbiolover/housing-nutrition-label/issues/239)) ([f8c73f5](https://github.com/compbiolover/housing-nutrition-label/commit/f8c73f5612eef945ff8ece52adcac8f79f28db08))
* **assessment:** encode West South Central classification rules ([#233](https://github.com/compbiolover/housing-nutrition-label/issues/233)) ([a21567d](https://github.com/compbiolover/housing-nutrition-label/commit/a21567d0094bf5ac7be0733dfc8a66513bdf2fca))


### Bug Fixes

* **assessment:** retract a wrong South Carolina note, and size the real defect ([#237](https://github.com/compbiolover/housing-nutrition-label/issues/237)) ([c49adbf](https://github.com/compbiolover/housing-nutrition-label/commit/c49adbf404808e3d24bfb3b83243e199ae6baa0e))
* **score:** add a large-multifamily archetype to the reference distribution ([#235](https://github.com/compbiolover/housing-nutrition-label/issues/235)) ([ab5e363](https://github.com/compbiolover/housing-nutrition-label/commit/ab5e363c51e516c15a88472127259f90109d684d))

## [0.1.72](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.71...v0.1.72) (2026-07-30)


### Bug Fixes

* reconcile the fiscal ratio's revenue scope with its cost scope ([#226](https://github.com/compbiolover/housing-nutrition-label/issues/226)) ([117fbfe](https://github.com/compbiolover/housing-nutrition-label/commit/117fbfe1fb9fa1f07eeb97211f1857af5d5edfee))

## [0.1.71](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.70...v0.1.71) (2026-07-29)


### Features

* calibrate the last v1 resilience bonuses against the literature ([#220](https://github.com/compbiolover/housing-nutrition-label/issues/220)) ([a6e0f2b](https://github.com/compbiolover/housing-nutrition-label/commit/a6e0f2b94f16a24ff621a2f0fd66ca69c68dae12))
* redraw the icons in Harbor and price two modifiers off loss ([#223](https://github.com/compbiolover/housing-nutrition-label/issues/223)) ([81c1b0c](https://github.com/compbiolover/housing-nutrition-label/commit/81c1b0ca579c90df217a3f0fe914e641c15b95fa))


### Bug Fixes

* close out the remaining resilience calibration follow-ons ([#224](https://github.com/compbiolover/housing-nutrition-label/issues/224)) ([16b4b1e](https://github.com/compbiolover/housing-nutrition-label/commit/16b4b1e149d42020e27917a6db4b9f5ab1835ff4))
* only credit foundation seismic retrofits where they are possible ([#222](https://github.com/compbiolover/housing-nutrition-label/issues/222)) ([f61f592](https://github.com/compbiolover/housing-nutrition-label/commit/f61f5922a28ff35ff1c383f784bae6c407fc24e2))
* re-derive the last six resilience constants from loss data ([#225](https://github.com/compbiolover/housing-nutrition-label/issues/225)) ([e1ed6fb](https://github.com/compbiolover/housing-nutrition-label/commit/e1ed6fb0b698fbcf02cc5f59c3e00b7542e33f95))

## [0.1.70](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.69...v0.1.70) (2026-07-27)


### Bug Fixes

* bring the scored label into view on a phone ([#218](https://github.com/compbiolover/housing-nutrition-label/issues/218)) ([3169671](https://github.com/compbiolover/housing-nutrition-label/commit/31696713d9bc29dbffa4e50574d9a878c389abd1))

## [0.1.69](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.68...v0.1.69) (2026-07-27)


### Features

* fold the density view into the toggle and rewrite the label for lay readers ([#216](https://github.com/compbiolover/housing-nutrition-label/issues/216)) ([29343e6](https://github.com/compbiolover/housing-nutrition-label/commit/29343e65c793793a8eff62578c21efda4cd3fde9))

## [0.1.68](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.67...v0.1.68) (2026-07-26)


### Bug Fixes

* distinguish grid-region resolution from county on the Reference page ([#214](https://github.com/compbiolover/housing-nutrition-label/issues/214)) ([3a3fbdf](https://github.com/compbiolover/housing-nutrition-label/commit/3a3fbdf9731c478da9974d02a5015ad6f37c3b94))

## [0.1.67](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.66...v0.1.67) (2026-07-26)


### Bug Fixes

* re-light the page title in dark mode ([#212](https://github.com/compbiolover/housing-nutrition-label/issues/212)) ([8381788](https://github.com/compbiolover/housing-nutrition-label/commit/83817889859d09441647909cb787f81e8858551f))

## [0.1.66](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.65...v0.1.66) (2026-07-26)


### Bug Fixes

* name the scored place by the address that was entered ([#210](https://github.com/compbiolover/housing-nutrition-label/issues/210)) ([9b80e8d](https://github.com/compbiolover/housing-nutrition-label/commit/9b80e8d542d1e84f0abe7346a1b6c9fd6b835be3))

## [0.1.65](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.64...v0.1.65) (2026-07-25)


### Features

* show when a score is running and when it lands ([#207](https://github.com/compbiolover/housing-nutrition-label/issues/207)) ([99d2540](https://github.com/compbiolover/housing-nutrition-label/commit/99d25402773090cf8a185254bcb28072d4f5580f))


### Bug Fixes

* make the hero's callouts and density table readable ([#209](https://github.com/compbiolover/housing-nutrition-label/issues/209)) ([9a926dd](https://github.com/compbiolover/housing-nutrition-label/commit/9a926dd1ca0c0ce2ea08581c2b1106f277bbce34))

## [0.1.64](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.63...v0.1.64) (2026-07-24)


### Features

* restyle the reference and setup pages ([#205](https://github.com/compbiolover/housing-nutrition-label/issues/205)) ([1134848](https://github.com/compbiolover/housing-nutrition-label/commit/11348484c47a4d303b0846a792951719bffd9fb3))

## [0.1.63](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.62...v0.1.63) (2026-07-24)


### Features

* accessibility and readability follow-ups ([#204](https://github.com/compbiolover/housing-nutrition-label/issues/204)) ([2a312cf](https://github.com/compbiolover/housing-nutrition-label/commit/2a312cf5235fe8b8bddb4f7fa38c4d178f613f83))
* accessibility pass and Bureau Blue (Harbor) palette ([#202](https://github.com/compbiolover/housing-nutrition-label/issues/202)) ([68668fc](https://github.com/compbiolover/housing-nutrition-label/commit/68668fc8be67a743758b983e5ddfe317fa0d2c4c))

## [0.1.62](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.61...v0.1.62) (2026-07-24)


### Bug Fixes

* group address-form buttons so none orphan-wraps ([#200](https://github.com/compbiolover/housing-nutrition-label/issues/200)) ([fd80b65](https://github.com/compbiolover/housing-nutrition-label/commit/fd80b652571acecace94ff4195d7fb7ce60bd56f))

## [0.1.61](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.60...v0.1.61) (2026-07-21)


### Features

* **docs:** auto-sync Setup & Reference pages with the scoring engine ([#196](https://github.com/compbiolover/housing-nutrition-label/issues/196)) ([28a21fa](https://github.com/compbiolover/housing-nutrition-label/commit/28a21fa539579f58916eac858e97b02c1b00ff11))

## [0.1.60](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.59...v0.1.60) (2026-07-21)


### Features

* pre-score non-residential hint + Google Autocomplete typeahead (session tokens) ([#193](https://github.com/compbiolover/housing-nutrition-label/issues/193)) ([9f31845](https://github.com/compbiolover/housing-nutrition-label/commit/9f318453854226514703435e7766bb28616e9744))


### Bug Fixes

* code-review findings — residential screen override + non-residential flag on /place failure ([#195](https://github.com/compbiolover/housing-nutrition-label/issues/195)) ([5ab940b](https://github.com/compbiolover/housing-nutrition-label/commit/5ab940b4a4784ab6ef1128eb3166cbf0237cd1fb))

## [0.1.59](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.58...v0.1.59) (2026-07-21)


### Features

* **api:** make Google Places key failures diagnosable (debug probe + logging) ([#191](https://github.com/compbiolover/housing-nutrition-label/issues/191)) ([cb382d7](https://github.com/compbiolover/housing-nutrition-label/commit/cb382d74116d341d999383c6fb3b5cd7b7978669))

## [0.1.58](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.57...v0.1.58) (2026-07-21)


### Bug Fixes

* residential-only screen (reject stadiums/offices) + Google Places typeahead ([#189](https://github.com/compbiolover/housing-nutrition-label/issues/189)) ([e9b6a78](https://github.com/compbiolover/housing-nutrition-label/commit/e9b6a78e118ee88c0172fdc7fa1e8666ecdde857))

## [0.1.57](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.56...v0.1.57) (2026-07-21)


### Features

* **web:** methodology page — back-to-top button, compact & icon-anchored cards ([#188](https://github.com/compbiolover/housing-nutrition-label/issues/188)) ([fe59488](https://github.com/compbiolover/housing-nutrition-label/commit/fe59488aeba76fa6314c155a0c3ced7dfbadb8b5))
* **web:** wait for input, clearer view modes, and place-name search ([#186](https://github.com/compbiolover/housing-nutrition-label/issues/186)) ([742271b](https://github.com/compbiolover/housing-nutrition-label/commit/742271b9097156894a81a3c4fc44d74b2af7e046))

## [0.1.56](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.55...v0.1.56) (2026-07-20)


### Features

* **water:** score the zero-inflated exposure with a hurdle model ([#184](https://github.com/compbiolover/housing-nutrition-label/issues/184)) ([ea21b10](https://github.com/compbiolover/housing-nutrition-label/commit/ea21b1062fc5a73c79250f7b77030446ba02e67d))

## [0.1.55](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.54...v0.1.55) (2026-07-20)


### Bug Fixes

* keep the non-residential notice UI-agnostic (drop CLI/override text) ([#182](https://github.com/compbiolover/housing-nutrition-label/issues/182)) ([3e28fbc](https://github.com/compbiolover/housing-nutrition-label/commit/3e28fbcdb9315bebfb39fce4f4f6048cacfd56e4))

## [0.1.54](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.53...v0.1.54) (2026-07-20)


### Features

* screen out non-residential addresses + self-syncing README roadmap ([#180](https://github.com/compbiolover/housing-nutrition-label/issues/180)) ([bf30fd4](https://github.com/compbiolover/housing-nutrition-label/commit/bf30fd4e194bbc45bbbcac1672ef019958600633))

## [0.1.53](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.52...v0.1.53) (2026-07-19)


### Bug Fixes

* **docs:** contain wide tables so pages don't overflow past the sticky nav ([#178](https://github.com/compbiolover/housing-nutrition-label/issues/178)) ([2fc6474](https://github.com/compbiolover/housing-nutrition-label/commit/2fc64749f23fa667cf79121b2d4ff9e0e18c5b65))

## [0.1.52](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.51...v0.1.52) (2026-07-19)


### Bug Fixes

* **docs:** keep grade badge inline with score in comparison tables ([#176](https://github.com/compbiolover/housing-nutrition-label/issues/176)) ([09e3247](https://github.com/compbiolover/housing-nutrition-label/commit/09e32471c5ce37ca8f4cd29332d69671ad14d489))

## [0.1.51](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.50...v0.1.51) (2026-07-18)


### Features

* add Noise dimension (transportation-noise exposure, tract-level) ([#173](https://github.com/compbiolover/housing-nutrition-label/issues/173)) ([30d0824](https://github.com/compbiolover/housing-nutrition-label/commit/30d0824116c1fdb4355e9099c6730ae32acf4d73))
* add Water Quality dimension (EPA SDWIS drinking-water compliance, county-level) ([#174](https://github.com/compbiolover/housing-nutrition-label/issues/174)) ([6edee7a](https://github.com/compbiolover/housing-nutrition-label/commit/6edee7aa7169ca9180ab6c1a6a48378ff73a5cb6))

## [0.1.50](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.49...v0.1.50) (2026-07-18)


### Features

* add Air Quality dimension (PM2.5 + ozone + radon) ([#170](https://github.com/compbiolover/housing-nutrition-label/issues/170)) ([03899b0](https://github.com/compbiolover/housing-nutrition-label/commit/03899b00c42dd713585cffadfdd0afdb32cbd9c3))
* add Solar Potential dimension (rooftop PV yield + savings + CO₂ avoided) ([#172](https://github.com/compbiolover/housing-nutrition-label/issues/172)) ([8e6626b](https://github.com/compbiolover/housing-nutrition-label/commit/8e6626baecd32a645340cff95f4d60dfa9d01544))
* **air-quality:** resolve PM2.5 + ozone at the census tract ([#171](https://github.com/compbiolover/housing-nutrition-label/issues/171)) ([a144be2](https://github.com/compbiolover/housing-nutrition-label/commit/a144be2779bccb290c08d2a9374dc2dd18c4e946))


### Code Refactoring

* consolidate duplicated haversine + _num helpers onto shared modules ([#169](https://github.com/compbiolover/housing-nutrition-label/issues/169)) ([8cc3453](https://github.com/compbiolover/housing-nutrition-label/commit/8cc34533dde9f0f4cec6170f0ab6028690ae918f))
* share resilience score primitives between simulator and batch scorer ([#167](https://github.com/compbiolover/housing-nutrition-label/issues/167)) ([f1af7f6](https://github.com/compbiolover/housing-nutrition-label/commit/f1af7f637afad12212d9b45ed69faa504165d6cb))

## [0.1.49](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.48...v0.1.49) (2026-07-17)


### Code Refactoring

* delete the orphaned enrich/walkscore.py + stale Walk Score docs ([#166](https://github.com/compbiolover/housing-nutrition-label/issues/166)) ([d9e6d6a](https://github.com/compbiolover/housing-nutrition-label/commit/d9e6d6ac8c8d16d7cdda6400175b2e8933f42635))
* remove the Shelby batch pipeline and local-grade machinery ([#164](https://github.com/compbiolover/housing-nutrition-label/issues/164)) ([f1e6710](https://github.com/compbiolover/housing-nutrition-label/commit/f1e671024ed1329d1c3937d769a849391e3b141d))

## [0.1.48](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.47...v0.1.48) (2026-07-17)


### Bug Fixes

* don't cache degraded labels when NSI structure detection is unavailable ([#162](https://github.com/compbiolover/housing-nutrition-label/issues/162)) ([91b9786](https://github.com/compbiolover/housing-nutrition-label/commit/91b978661b68c86e2c16035b96e5b0422bbb94e1))

## [0.1.47](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.46...v0.1.47) (2026-07-16)


### Features

* add NREL Cambium 2023 LRMER marginal grid emissions to Environmental ([#161](https://github.com/compbiolover/housing-nutrition-label/issues/161)) ([9239200](https://github.com/compbiolover/housing-nutrition-label/commit/923920007774b3f038a2eb76d94abb2f16477a04))
* base the Energy EUI on NREL ResStock zone×vintage medians ([#158](https://github.com/compbiolover/housing-nutrition-label/issues/158)) ([b120975](https://github.com/compbiolover/housing-nutrition-label/commit/b120975442a9480cc2cdb9fa2283131d97e9198f))
* key ResStock energy on building type + ResStock foundation/HVAC factors ([#160](https://github.com/compbiolover/housing-nutrition-label/issues/160)) ([4556680](https://github.com/compbiolover/housing-nutrition-label/commit/45566807c3224ae6cf8f398f3ab79eaac217e1d5))

## [0.1.46](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.45...v0.1.46) (2026-07-15)


### Features

* add education and jobs to the Socioeconomic index ([#153](https://github.com/compbiolover/housing-nutrition-label/issues/153)) ([098d510](https://github.com/compbiolover/housing-nutrition-label/commit/098d51030ee09117f824336ecc13a02d257861f8))

## [0.1.45](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.44...v0.1.45) (2026-07-15)


### Bug Fixes

* hide the density-comparison button for detected multi-unit buildings ([#151](https://github.com/compbiolover/housing-nutrition-label/issues/151)) ([06e3802](https://github.com/compbiolover/housing-nutrition-label/commit/06e3802ea1fbbe05a5ae58a642951a81c7e37a9f))

## [0.1.44](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.43...v0.1.44) (2026-07-15)


### Bug Fixes

* show the density cost line for NSI-detected multi-unit buildings ([#149](https://github.com/compbiolover/housing-nutrition-label/issues/149)) ([82e00cb](https://github.com/compbiolover/housing-nutrition-label/commit/82e00cbbd707dd86b3a87865f281728e5ac54537))

## [0.1.43](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.42...v0.1.43) (2026-07-15)


### Bug Fixes

* make the multi-unit density cost line isolate density, not size ([#147](https://github.com/compbiolover/housing-nutrition-label/issues/147)) ([b16441e](https://github.com/compbiolover/housing-nutrition-label/commit/b16441eb960d0503f8a83872ec02601ca9885e03))

## [0.1.42](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.41...v0.1.42) (2026-07-15)


### Features

* capture multi-unit density in infrastructure burden and add a vs-detached cost line ([#145](https://github.com/compbiolover/housing-nutrition-label/issues/145)) ([b31e3af](https://github.com/compbiolover/housing-nutrition-label/commit/b31e3afdc810c9676c8ff6a68def71050dca7813))

## [0.1.41](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.40...v0.1.41) (2026-07-15)


### Code Refactoring

* **web:** unify the scoring UI into one LabelForm widget ([#143](https://github.com/compbiolover/housing-nutrition-label/issues/143)) ([e9cd984](https://github.com/compbiolover/housing-nutrition-label/commit/e9cd984f604aa39d957ab78305a58e5c1e1fa63c))

## [0.1.40](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.39...v0.1.40) (2026-07-15)


### Bug Fixes

* size-match the cost-over-mortgage baseline comparable ([#141](https://github.com/compbiolover/housing-nutrition-label/issues/141)) ([cc76137](https://github.com/compbiolover/housing-nutrition-label/commit/cc761375bf56f1135d991d5d22de50f452e8d9cf))

## [0.1.39](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.38...v0.1.39) (2026-07-15)


### Features

* converge BRM onto one continuous, uncapped model ([#138](https://github.com/compbiolover/housing-nutrition-label/issues/138)) ([81ca12a](https://github.com/compbiolover/housing-nutrition-label/commit/81ca12a6da774d31fef78e808008f1b11334a839))

## [0.1.38](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.37...v0.1.38) (2026-07-11)


### Features

* consolidate tornado hazard onto FEMA NRI, retiring the SPC model ([#136](https://github.com/compbiolover/housing-nutrition-label/issues/136)) ([a386e08](https://github.com/compbiolover/housing-nutrition-label/commit/a386e084d6980764af11be16e95df186a169cd84))
* true seismic return periods from USGS 2023 NSHM hazard curve ([#135](https://github.com/compbiolover/housing-nutrition-label/issues/135)) ([6f2c648](https://github.com/compbiolover/housing-nutrition-label/commit/6f2c648a005a19e0b2260293db1a4dd69b12f0e4))


### Bug Fixes

* activate real footprint for geocoded addresses + refresh embodied confidence copy ([#133](https://github.com/compbiolover/housing-nutrition-label/issues/133)) ([07aec31](https://github.com/compbiolover/housing-nutrition-label/commit/07aec313695920f6c4f326837269bb889cf50753))

## [0.1.37](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.36...v0.1.37) (2026-07-10)


### Features

* bottom-up embodied carbon from industry-average EPD factors ([#129](https://github.com/compbiolover/housing-nutrition-label/issues/129)) ([3b8335c](https://github.com/compbiolover/housing-nutrition-label/commit/3b8335ce3647d51a107100dfa8c47b5779ba152b))
* geometry-aware embodied carbon (per-home takeoffs + basement depth) ([#131](https://github.com/compbiolover/housing-nutrition-label/issues/131)) ([407fc25](https://github.com/compbiolover/housing-nutrition-label/commit/407fc258cde97763ab403cc6466c5b4c9cf48522))
* real building footprint (USA Structures) for embodied carbon ([#132](https://github.com/compbiolover/housing-nutrition-label/issues/132)) ([e18fb8d](https://github.com/compbiolover/housing-nutrition-label/commit/e18fb8dc6a2acc9bc3f126c24e17479515ab7860))

## [0.1.36](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.35...v0.1.36) (2026-07-10)


### Performance Improvements

* store tract crosswalks columnar to cut ~320 MB of RSS ([#126](https://github.com/compbiolover/housing-nutrition-label/issues/126)) ([280d907](https://github.com/compbiolover/housing-nutrition-label/commit/280d9074e088e06784bdd2840bc60ae492a8920a))

## [0.1.35](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.34...v0.1.35) (2026-07-10)


### Features

* auto-fill home value from the census-tract median, not county ([#124](https://github.com/compbiolover/housing-nutrition-label/issues/124)) ([7643aad](https://github.com/compbiolover/housing-nutrition-label/commit/7643aada643e12372c20d875ce19ff7c0f175b92))

## [0.1.34](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.33...v0.1.34) (2026-07-10)


### Features

* realistic cluster unit count + net-of-common-area per-unit sqft ([#121](https://github.com/compbiolover/housing-nutrition-label/issues/121)) ([b332d8d](https://github.com/compbiolover/housing-nutrition-label/commit/b332d8dce774326618ebe63b487b2f904fd45e9c))

## [0.1.33](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.32...v0.1.33) (2026-07-10)


### Bug Fixes

* report one dwelling's sqft for an NSI apartment cluster ([#119](https://github.com/compbiolover/housing-nutrition-label/issues/119)) ([4c2a9fd](https://github.com/compbiolover/housing-nutrition-label/commit/4c2a9fdcba40803138f8096b8d9a811411599e41))

## [0.1.32](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.31...v0.1.32) (2026-07-10)


### Bug Fixes

* score a detected multi-unit building per dwelling unit ([#117](https://github.com/compbiolover/housing-nutrition-label/issues/117)) ([c2c9d9e](https://github.com/compbiolover/housing-nutrition-label/commit/c2c9d9ef50c761dd95a48bfc72b23c5dfb13e9b1))

## [0.1.31](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.30...v0.1.31) (2026-07-10)


### Bug Fixes

* detect downtown high-rises correctly in address auto-fill ([#115](https://github.com/compbiolover/housing-nutrition-label/issues/115)) ([8e8c39f](https://github.com/compbiolover/housing-nutrition-label/commit/8e8c39fd9d7aaa74698bd4307c9efeae0156e519))

## [0.1.30](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.29...v0.1.30) (2026-07-09)


### Features

* address auto-fill + per-dimension national percentiles ([#113](https://github.com/compbiolover/housing-nutrition-label/issues/113)) ([ad885f7](https://github.com/compbiolover/housing-nutrition-label/commit/ad885f75e56ea5f58f321c7935f01eb8ee0ba7b5))
* de-Shelbyfy the batch pipeline + bring auto-fill/percentiles to the Label page ([#114](https://github.com/compbiolover/housing-nutrition-label/issues/114)) ([89f6f9f](https://github.com/compbiolover/housing-nutrition-label/commit/89f6f9fe5d93d196b3b5a9c18de2c307b68729b0))
* score health, socioeconomic & walkability against national distributions ([#111](https://github.com/compbiolover/housing-nutrition-label/issues/111)) ([d25e8f9](https://github.com/compbiolover/housing-nutrition-label/commit/d25e8f9221220d77b4e9dd3e1a3bcf4b7572a8d7))

## [0.1.29](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.28...v0.1.29) (2026-07-08)


### Performance Improvements

* implement the streamlining &amp; performance audit ([#109](https://github.com/compbiolover/housing-nutrition-label/issues/109)) ([c44a7f5](https://github.com/compbiolover/housing-nutrition-label/commit/c44a7f548d8c0448d3cb4e9e905d3a70c8a0c50c))

## [0.1.28](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.27...v0.1.28) (2026-07-07)


### Features

* foundations & hardening — CI test gate, golden regression, dimension coverage, API cache + rate limiting ([#105](https://github.com/compbiolover/housing-nutrition-label/issues/105)) ([e7d55e6](https://github.com/compbiolover/housing-nutrition-label/commit/e7d55e6f983a28949e287378aad65c2809d801f9))

## [0.1.27](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.26...v0.1.27) (2026-07-07)


### Features

* **label:** shareable location URLs, "use my location", and remembered address ([#102](https://github.com/compbiolover/housing-nutrition-label/issues/102)) ([a305ca5](https://github.com/compbiolover/housing-nutrition-label/commit/a305ca5c16b3947a91e56d112412229547ec138a))

## [0.1.26](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.25...v0.1.26) (2026-07-06)


### Bug Fixes

* expandable label rows now open on tap on iOS Safari ([#98](https://github.com/compbiolover/housing-nutrition-label/issues/98)) ([ea3c3f7](https://github.com/compbiolover/housing-nutrition-label/commit/ea3c3f7f9a8575558641d01302fee72184efb65a))

## [0.1.25](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.24...v0.1.25) (2026-07-06)


### Features

* tap/click any label row to reveal what it measures and the numbers behind it ([#96](https://github.com/compbiolover/housing-nutrition-label/issues/96)) ([ac6e4bb](https://github.com/compbiolover/housing-nutrition-label/commit/ac6e4bbc11c7ebe5102d9fa5f7aa1486ca2fe51f))

## [0.1.24](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.23...v0.1.24) (2026-07-06)


### Features

* auto-detect NSI-mislabeled apartment complexes from the address ([#93](https://github.com/compbiolover/housing-nutrition-label/issues/93)) ([62107f5](https://github.com/compbiolover/housing-nutrition-label/commit/62107f511174ee5a8ac294887941036d4e52b00e))

## [0.1.23](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.22...v0.1.23) (2026-07-05)


### Performance Improvements

* load only the two SPC columns the tornado rate needs (~27 MB saved) ([#91](https://github.com/compbiolover/housing-nutrition-label/issues/91)) ([23299ff](https://github.com/compbiolover/housing-nutrition-label/commit/23299ffb05952a27623bd591c3d60c0912719f12))

## [0.1.22](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.21...v0.1.22) (2026-07-05)


### Features

* web-form building-material + stories inputs for multi-unit buildings ([#88](https://github.com/compbiolover/housing-nutrition-label/issues/88)) ([f44833a](https://github.com/compbiolover/housing-nutrition-label/commit/f44833a9d96d67d35ee77108166eea7dbd41cd59))


### Performance Improvements

* curb Render memory growth (glibc trim + memoized tornado scan) ([#89](https://github.com/compbiolover/housing-nutrition-label/issues/89)) ([2899d53](https://github.com/compbiolover/housing-nutrition-label/commit/2899d53050f2a06ade9854076480307f813b94dd))

## [0.1.21](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.20...v0.1.21) (2026-07-05)


### Features

* trust a caller-entered structure when NSI misses multi-family ([#86](https://github.com/compbiolover/housing-nutrition-label/issues/86)) ([25d9c16](https://github.com/compbiolover/housing-nutrition-label/commit/25d9c163c07b7af9b2e585dbb7b5e23f003dc1f6))

## [0.1.20](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.19...v0.1.20) (2026-07-04)


### Features

* value dense housing by value-per-door income estimate — Phase 3b ([#84](https://github.com/compbiolover/housing-nutrition-label/issues/84)) ([ba19ff5](https://github.com/compbiolover/housing-nutrition-label/commit/ba19ff59ccdba2cb2e338d98b46c106c586bbabe))
* value-per-door data + lookup for dense housing — Phase 3a ([#82](https://github.com/compbiolover/housing-nutrition-label/issues/82)) ([6252dc0](https://github.com/compbiolover/housing-nutrition-label/commit/6252dc0b33393e34d998b056050f20fbf894de78))


### Bug Fixes

* put the dollar EAL on the per-unit value — dense-housing Phase 3c ([#85](https://github.com/compbiolover/housing-nutrition-label/issues/85)) ([590a037](https://github.com/compbiolover/housing-nutrition-label/commit/590a037719ba342d5ebfc95b2410045766b2d8c6))

## [0.1.19](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.18...v0.1.19) (2026-07-04)


### Bug Fixes

* stop double-dividing the auto-filled home value across units ([#80](https://github.com/compbiolover/housing-nutrition-label/issues/80)) ([aee850d](https://github.com/compbiolover/housing-nutrition-label/commit/aee850db4ee9071bd4be7fc3486469055f714ce1))

## [0.1.18](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.17...v0.1.18) (2026-07-04)


### Features

* multifamily environmental water — dense-housing Phase 2 (complete) ([#79](https://github.com/compbiolover/housing-nutrition-label/issues/79)) ([edd9771](https://github.com/compbiolover/housing-nutrition-label/commit/edd9771d81ae97bffbb7229b7266f1a6ec7914d0))
* multifamily infrastructure density — dense-housing Phase 2 ([#77](https://github.com/compbiolover/housing-nutrition-label/issues/77)) ([9e11177](https://github.com/compbiolover/housing-nutrition-label/commit/9e1117787226b661cb49b9338d6860d05e557779))

## [0.1.17](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.16...v0.1.17) (2026-07-04)


### Features

* detect building type + unit count from an address (dense-housing Phase 1) ([#73](https://github.com/compbiolover/housing-nutrition-label/issues/73)) ([024b9fb](https://github.com/compbiolover/housing-nutrition-label/commit/024b9fb7e994ea67b7b34e74f8537abbad0cba3c))
* multifamily durability (shared structural shell) — dense-housing Phase 2 ([#76](https://github.com/compbiolover/housing-nutrition-label/issues/76)) ([2da5081](https://github.com/compbiolover/housing-nutrition-label/commit/2da50814908a481a785ebca50fe6f15e15d9ea0e))
* multifamily resilience (material + floor-aware flood) — dense-housing Phase 2 ([#75](https://github.com/compbiolover/housing-nutrition-label/issues/75)) ([7c7a6a5](https://github.com/compbiolover/housing-nutrition-label/commit/7c7a6a5caba3b2d66d1005aef192ca68cf97f9d5))
* shared-wall energy credit for multi-unit homes (dense-housing Phase 2) ([#74](https://github.com/compbiolover/housing-nutrition-label/issues/74)) ([d82f267](https://github.com/compbiolover/housing-nutrition-label/commit/d82f267b5089aed69319a21d1f3eeb08ee8f623c))


### Bug Fixes

* flag multi-unit homes as approximate + dense-housing research (Phase 0) ([#71](https://github.com/compbiolover/housing-nutrition-label/issues/71)) ([e880983](https://github.com/compbiolover/housing-nutrition-label/commit/e8809837f67c996df7af041d67a9210f3173279a))

## [0.1.16](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.15...v0.1.16) (2026-07-03)


### Features

* generalize scoring beyond the Memphis pilot + plain-language pages ([#69](https://github.com/compbiolover/housing-nutrition-label/issues/69)) ([445b875](https://github.com/compbiolover/housing-nutrition-label/commit/445b87529aef24b6a82a343977fe0520b6d40db4))

## [0.1.15](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.14...v0.1.15) (2026-07-03)


### Code Refactoring

* share address autocomplete across all three label pages ([#64](https://github.com/compbiolover/housing-nutrition-label/issues/64)) ([ce6eb6c](https://github.com/compbiolover/housing-nutrition-label/commit/ce6eb6c5fff83d6ace417511b7d67acb9aaa25cb))

## [0.1.14](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.13...v0.1.14) (2026-07-02)


### Features

* address input on the Label page + live Examples comparison ([#62](https://github.com/compbiolover/housing-nutrition-label/issues/62)) ([13a20a4](https://github.com/compbiolover/housing-nutrition-label/commit/13a20a42d4eb906f250c3c89c44b2e0c1cf68c17))

## [0.1.13](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.12...v0.1.13) (2026-07-02)


### Features

* confidence + cost strip on the live label (home page & examples) ([#59](https://github.com/compbiolover/housing-nutrition-label/issues/59)) ([e7a38cb](https://github.com/compbiolover/housing-nutrition-label/commit/e7a38cb88fda35d5ea0b387f9b31aff54441da03))

## [0.1.12](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.11...v0.1.12) (2026-07-02)


### Features

* per-dimension confidence + composite confidence display (with research write-up) ([#57](https://github.com/compbiolover/housing-nutrition-label/issues/57)) ([d07b112](https://github.com/compbiolover/housing-nutrition-label/commit/d07b1122cdfc99c69372f4da9f4bf7a245c82584))

## [0.1.11](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.10...v0.1.11) (2026-07-02)


### Features

* "cost over a mortgage" strip + comparison mode (with research write-up) ([#55](https://github.com/compbiolover/housing-nutrition-label/issues/55)) ([9289034](https://github.com/compbiolover/housing-nutrition-label/commit/92890343b820a79b36432b3eb5ae3d376cb531f2))

## [0.1.10](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.9...v0.1.10) (2026-07-01)


### Features

* **climate:** add Argonne ClimRR Fire Weather Index fire leg ([#53](https://github.com/compbiolover/housing-nutrition-label/issues/53)) ([2737387](https://github.com/compbiolover/housing-nutrition-label/commit/2737387910da09ed6ce071b5b27d248dd1fc0fc7))

## [0.1.9](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.8...v0.1.9) (2026-06-28)


### Features

* credit small-scale infill — density-responsive cost curve + per-acre productivity lens ([#51](https://github.com/compbiolover/housing-nutrition-label/issues/51)) ([b3cb5d1](https://github.com/compbiolover/housing-nutrition-label/commit/b3cb5d154e86ffd2fd82d76e84125d3316c1b39e))

## [0.1.8](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.7...v0.1.8) (2026-06-28)


### Features

* auto-fill home value + reconcile school scope in Infrastructure Burden ([#49](https://github.com/compbiolover/housing-nutrition-label/issues/49)) ([38caf8b](https://github.com/compbiolover/housing-nutrition-label/commit/38caf8bb444cf1b3c1b06dcd61b0455095c44174))
* per-parcel density comparison (duplex/triplex/quadplex on the same lot) ([#50](https://github.com/compbiolover/housing-nutrition-label/issues/50)) ([6f0326f](https://github.com/compbiolover/housing-nutrition-label/commit/6f0326fb84574ae20c85839a1695e88992b3e5e4))
* re-anchor Infrastructure Burden score breakpoints to a national distribution ([#47](https://github.com/compbiolover/housing-nutrition-label/issues/47)) ([4e47d40](https://github.com/compbiolover/housing-nutrition-label/commit/4e47d408b44e2ea434ba437faa5cc7a81f1e6894))

## [0.1.7](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.6...v0.1.7) (2026-06-27)


### Features

* localize Infrastructure Burden revenue side (per-county property-tax rate) ([#45](https://github.com/compbiolover/housing-nutrition-label/issues/45)) ([5ab8919](https://github.com/compbiolover/housing-nutrition-label/commit/5ab89196215431b59956a9052ce45824c10fb1ea))

## [0.1.6](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.5...v0.1.6) (2026-06-27)


### Bug Fixes

* home-screen result caveat unreadable in light mode ([#43](https://github.com/compbiolover/housing-nutrition-label/issues/43)) ([ffddc32](https://github.com/compbiolover/housing-nutrition-label/commit/ffddc320dd276eef32ddac8ac7104d0eaf753d63))

## [0.1.5](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.4...v0.1.5) (2026-06-27)


### Bug Fixes

* home-screen search text invisible in light mode ([#41](https://github.com/compbiolover/housing-nutrition-label/issues/41)) ([a1a3627](https://github.com/compbiolover/housing-nutrition-label/commit/a1a36277d12c4c5f8390a8f5c6b2663d50539b42))

## [0.1.4](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.3...v0.1.4) (2026-06-27)


### Features

* locally calibrate Infrastructure Burden to county government finances ([#39](https://github.com/compbiolover/housing-nutrition-label/issues/39)) ([7c47898](https://github.com/compbiolover/housing-nutrition-label/commit/7c47898636fc222b87a9c9e91ac1121fc8d1124a))

## [0.1.3](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.2...v0.1.3) (2026-06-27)


### Features

* add location-based fire (wildfire) hazard to disaster resilience ([#37](https://github.com/compbiolover/housing-nutrition-label/issues/37)) ([459dbf2](https://github.com/compbiolover/housing-nutrition-label/commit/459dbf23103dfc320796673ba471bcf865efe827))

## [0.1.2](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.1...v0.1.2) (2026-06-27)


### Features

* make home-screen search match the examples page ([#35](https://github.com/compbiolover/housing-nutrition-label/issues/35)) ([8ad6719](https://github.com/compbiolover/housing-nutrition-label/commit/8ad6719f2dc5d02b9b6d49777f2bb470cf759d3e))

## [0.1.1](https://github.com/compbiolover/housing-nutrition-label/compare/v0.1.0...v0.1.1) (2026-06-26)


### Documentation

* complete methodology + label for all 9 dimensions ([#33](https://github.com/compbiolover/housing-nutrition-label/issues/33)) ([69bcf9c](https://github.com/compbiolover/housing-nutrition-label/commit/69bcf9c6fdf7082f83531088c4deb98062de27cf))
* refresh homepage (9 dimensions, address search, CMIP6-LOCA2) ([#32](https://github.com/compbiolover/housing-nutrition-label/issues/32)) ([bdf106e](https://github.com/compbiolover/housing-nutrition-label/commit/bdf106e4c50cb30d9c1fbbdcb0dd3976177941ef))

## [0.1.0] - 2026-06-26

Initial baseline.

### Added
- Multi-dimensional housing "nutrition label" scoring across nine dimensions
  (resilience, energy efficiency, durability, environmental footprint, infrastructure
  burden, health, socioeconomic, walkability, and climate).
- **Climate Projections** with genuinely sub-county resolution from the USGS
  CMIP6-LOCA2 ensemble mean (~6 km), sampled at each census tract's internal point
  (county = the mean of its tracts), with a tract → county → national fallback.
- Reproducible, keyless data builds under `scripts/` (climate, eGRID, seismic) and a
  static label UI at [housinglabel.dev](https://housinglabel.dev).

[0.1.0]: https://github.com/compbiolover/housing-nutrition-label/releases/tag/v0.1.0

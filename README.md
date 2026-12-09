# dotfiles

## Rust compiler cache

On macOS, install Kache with `brew install kunobi-ninja/kunobi/kache`. On Linux,
use a [release archive](https://github.com/kunobi-ninja/kache/releases) and keep
`kache` and `kache-engine` together on `PATH`, or run
`cargo install kache --locked` with Rust 1.95 or later.

Open a new Zsh session. The shared macOS and Linux configuration sets
`RUSTC_WRAPPER` to Kache when it is on `PATH` and the variable is unset. Set
`RUSTC_WRAPPER=` for a single Cargo command to bypass the wrapper.

Kache cleans up targets whose workspace was deleted, build outputs for
dependency versions no longer in `Cargo.lock`, and build outputs unused for
30 days. Set the corresponding `KACHE_AUTO_CLEAN_*` variables in your
environment or in `~/.zshenv.local` to override these defaults. Environment
variables take precedence over Kache's configuration file.

To apply this change to an existing setup, rerun `home/setup_linux.sh` or
`home/setup_mac.sh` and open a new Zsh session. If a Kache daemon is already
running, run `kache daemon restart` from the updated session so it picks up
the new settings.

## License

- MIT License.

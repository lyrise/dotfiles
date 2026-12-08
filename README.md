# dotfiles

## Rust compiler cache

On macOS, install Kache with `brew install kunobi-ninja/kunobi/kache`. On Linux,
use a [release archive](https://github.com/kunobi-ninja/kache/releases) and keep
`kache` and `kache-engine` together on `PATH`, or run
`cargo install kache --locked` with Rust 1.95 or later.

Open a new Zsh session. The shared macOS and Linux configuration sets
`RUSTC_WRAPPER` to Kache when it is on `PATH` and the variable is unset. Set
`RUSTC_WRAPPER=` for a single Cargo command to bypass the wrapper.

## License

- MIT License.

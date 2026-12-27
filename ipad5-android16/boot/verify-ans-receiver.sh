# Sourced inside a private copy of a J72t receiver or its VM input directory.
# Each digest pins one complete set including image, initrd, DTB and arguments.
case "$(sha256sum SHA256SUMS)" in
    'baa86a582d7556505b2c7ddf717bbbe94ff2a980d56daec123229e9c3a3ee2e2  SHA256SUMS')
        echo "PowerVR receiver" ;;
    'a4a8fbce944a66a69af0605a03a4f9f8e4e67343dd277ef4cfc2ee53ad02d062  SHA256SUMS')
        echo "Opaque XRGB receiver" ;;
    *) echo "Unexpected receiver manifest" >&2; exit 1 ;;
esac
sha256sum -c SHA256SUMS

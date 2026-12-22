// Independent synthetic example. One request per object, serialized calls only.
enum class Outcome { ok, failed, cancelled };
struct Buffer { bool held = false; };
using Callback = void (*)(Buffer &, Outcome) noexcept;

class Request {
    Buffer *pending = nullptr;
    Callback deliver;
    bool accepted = false;

    bool finish(Outcome status) {
        if (!pending) return false;
        Buffer *buffer = pending;
        pending = nullptr;
        buffer->held = false;
        deliver(*buffer, status);
        return true;
    }

public:
    explicit Request(Callback cb) : deliver(cb) {}
    Request(const Request &) = delete;
    Request &operator=(const Request &) = delete;

    // The owner keeps the buffer alive through callback return.
    bool submit(Buffer &buffer) {
        if (accepted || buffer.held || !deliver) return false;
        accepted = buffer.held = true;
        pending = &buffer;
        return true;
    }
    bool process(bool device_ok) {
        return finish(device_ok ? Outcome::ok : Outcome::failed);
    }
    bool cancel() { return finish(Outcome::cancelled); }
};

#include "request.cpp"
#include <cassert>

static int count;
static Request *current;
static Outcome expected;

static void result(Buffer &buffer, Outcome status) noexcept {
    assert(!buffer.held && status == expected);
    ++count;
    assert(!current->cancel());
    assert(!current->process(true));
}

int main() {
    for (int i = 0; i < 3; ++i) {
        Buffer buffer;
        Request request(result);
        current = &request;
        assert(!request.cancel());
        assert(request.submit(buffer));
        assert(buffer.held && !request.submit(buffer));
        expected = i == 0 ? Outcome::ok : i == 1 ? Outcome::failed : Outcome::cancelled;
        assert(i == 2 ? request.cancel() : request.process(i == 0));
        assert(!buffer.held && count == i + 1);
        assert(!request.process(true) && !request.cancel());
    }
}

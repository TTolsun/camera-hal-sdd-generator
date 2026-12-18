from sdd.design_study.relations import Relations


def test_callback_and_member_leads_are_bidirectional_and_ambiguous():
    index = Relations()
    index.add('front.cc', 'out->deliver(x); hook(&Client::onTimeout);')
    index.add('sink.cc', 'void Sink::deliver(int x) {}')
    index.add('other.cc', 'void Other::deliver(int x) {}')
    index.add('client.cc', 'void Client::onTimeout() { mutex.lock(); }')
    edges = index.links()
    assert edges['front.cc'] == {'sink.cc': ['deliver'], 'other.cc': ['deliver'],
                                 'client.cc': ['onTimeout']}
    assert edges['client.cc']['front.cc'] == ['onTimeout']
    assert 'mutex' in index.areas['synchronization']['client.cc']
    assert 'onTimeout' in index.areas['recovery']['front.cc']


def test_common_names_do_not_explode_graph():
    index = Relations()
    index.add('caller.c', 'api->run();')
    for n in range(10):
        index.add(f'impl{n}.cpp', f'void Driver{n}::run() {{}}')
    assert index.links() == {}

# sky_sign_test.py
# skypuppy3d board, signature test: run it from Thonny on a board that already has the board's files on it (it uses
# the board's own sky/updater.py). It checks one known signature, then times how long the board takes to check it,
# which is the work the board does once an hour before it trusts an update list. No Wi-Fi or panels needed.
#
# The key below is a public key made only for this test; its private half was thrown away when the test was made.
import time

from sky import updater

KEY = (int('a507e5c151044615197e76a866dd5bd6cdc65bcb7d3ed79d54245827f3deac1058473453201a438bddfd419793049c080c07c304628c8915e78062ba027edf5fdabc62b07ea1d86ba9c55c19a91bcf42e94ba9f3c860bc72a7ddbc0921b15238be0d61fbbf41d4888a443d8ac68ba89959cb89680296082b59d794b812697223043ad7ec18fdf06ac0cdf0caf7208f32022f4f26fd21bdb8c4fbbca1da7fbad18e0ca3f12b22f9a367c6b7bed34c3c0044f8b980f974220e128a3f1f2bb1da67e63179370aade817bec4e56648b8f933fc09fddb17fd822b8179be047527d3334af8b7c7d49b98e55617d8436a76814d774513d19678c29ac719924d4e7d2d6128777a9eded6cb7b89cd1eb01e13b51e9e1654217bf14f5150fef94d756bd36aaa89307648b090bfd912841dacf2809fc6fb2d6a14ceb52a30112619c556cb5732319cdc8dacbb617a294b91adbffe571b4330a7acc55ee12af6cb458103a1ee4f2977493dae741a2091052184a06ce2e9c9f2d1afb859597692160b9c82cdf3', 16), 0x10001)
MESSAGE = b'skypuppy3d signature timing test\n'
SIGNATURE = '7b009dbde4b08039cc9c20610c5cf0419e0a48eaf1895fd2990c205700a5c99addfaf65418083e92908ac409c4e455d6c0e995bc5234c51767d8e7cd5182490996306f411d6d3761c5fd3925f10b47293da6a88e6170aef9e8fe8e574141f05a6903c2e24f7f4be210a403acee801d79e0efe37122425dcd1e5b2dbbc2bb8af63b49dbb5f6befc89ec60dcec85d4aff84bb4205eceeb5d502767002182fd29f32ee4f4b8a26284048be3f133bc9b34ec70c1bd6cee7fe7f2b733307c127680469d78b7f8c17d7d8abcd70d7d02d54072c69cf2fcc365face43b55fe6445a05262b107d8947615fe407e3918910c335a3fb3204413acffdeec60a5d1d1a1e8533230515f49eb2d033a296c0fc24c9df9808b4144218d9569dbcf580773e37e1d51d617eca64c3c5761cd6ce1f5e8ec6d00f6ab754cfb850367ef53d49a719203c56464576328f0cede1cd32dbe50fdd969221c298f3346d98b8cce21fe12ce535bc29b2d5a2b9c3e84086e4d4c7ff57d4ca2c0dc0f7fb8a7168af5b83aa76a59d'

print('Checking a known good signature...')
start = time.ticks_ms()
good = updater.signed(KEY, MESSAGE, SIGNATURE)
took = time.ticks_diff(time.ticks_ms(), start)
bad = updater.signed(KEY, MESSAGE + b'x', SIGNATURE)
print('Good signature accepted:', good)
print('Changed message refused:', not bad)
print('One check took', took, 'ms')
print('TEST PASSED' if good and not bad else 'TEST FAILED')

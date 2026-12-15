"""应用适配层契约。没有修改上游，也不声称这些是上游自带的契约。"""
import icontract


@icontract.require(lambda length: length >= 0)
@icontract.require(lambda size: size > 0)
@icontract.ensure(lambda length, size, result: result * size >= length)
@icontract.ensure(lambda length, size, result: result == 0 or (result - 1) * size < length)
def chunk_count(length: int, size: int) -> int:
    return (length + size - 1) // size


@icontract.require(lambda values: len(values) <= 8)
@icontract.require(lambda size: 1 <= size <= 8)
@icontract.ensure(lambda values, result: [x for group in result for x in group] == values)
@icontract.ensure(lambda size, result: all(0 < len(group) <= size for group in result))
def checked_chunked(values: list[int], size: int) -> list[list[int]]:
    from more_itertools import chunked
    return list(chunked(values, size))


@icontract.require(lambda length: length >= 0)
@icontract.require(lambda size: size > 0)
@icontract.ensure(lambda length, size, result: result * size >= length)
def wrong_chunk_count(length: int, size: int) -> int:
    """教学注入的向下取整错误；反例只属于本函数，不是上游漏洞。"""
    return length // size

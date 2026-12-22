"""Shared naming rules: the Go reference's CamelCase names to tsb's snake_case names."""
import re

# Acronyms that read as one word.
_ACRONYMS = ["JSDoc", "JSX", "Jsx", "CommonJS", "NodeJS", "ESNext", "TSX", "JSON", "UTF16", "UTF8", "URI", "API",
             "ECMA", "AMD", "UMD", "CJS", "ESM", "ID", "JS", "TS", "ES", "IO", "OK"]

# Words that Blood reserves, and what tsb writes instead.
RESERVED = {"type": "ty", "namespace": "ns", "in": "in_", "is": "is_", "match": "match_", "move": "move_", "mut": "mut_",
            "view": "view_", "fn": "fn_", "loop": "loop_", "if": "if_", "else": "else_", "for": "for_", "while": "while_",
            "let": "let_", "const": "const_", "struct": "struct_", "enum": "enum_", "trait": "trait_", "impl": "impl_",
            "pub": "pub_", "priv": "priv_", "test": "test_", "assert": "assert_", "return": "return_", "break": "break_",
            "continue": "continue_", "fail": "fail_", "fails": "fails_", "needs": "needs_", "provide": "provide_",
            "service": "service_", "layer": "layer_", "bundle": "bundle_", "region": "region_", "recur": "recur_",
            "scope": "scope_", "fork": "fork_", "all": "all_", "race": "race_", "catch": "catch_", "try": "try_",
            "defer": "defer_", "errdefer": "errdefer_", "linear": "linear_", "where": "where_", "requires": "requires_",
            "ensures": "ensures_", "from": "from_", "dyn": "dyn_", "extern": "extern_", "true": "true_", "false": "false_",
            "self": "self_", "default": "default_", "simd": "simd_", "with": "with_", "as": "as_", "use": "use_"}


def snake(name: str) -> str:
    s = name
    for a in _ACRONYMS:
        s = re.sub(a + r"(?![a-z])", lambda m, a=a: a[0].upper() + a[1:].lower(), s)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    s = s.lower()
    return s


def ident(name: str) -> str:
    s = snake(name)
    return RESERVED.get(s, s)

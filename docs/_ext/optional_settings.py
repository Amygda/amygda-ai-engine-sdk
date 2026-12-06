"""Show optional settings as optional, not by the SDK's internal "not given" marker."""

from __future__ import annotations

from typing import Any

import griffe


class OptionalSettings(griffe.Extension):
    def on_function_instance(self, *, func: griffe.Function, **kwargs: Any) -> None:
        for parameter in func.parameters:
            if str(parameter.default) != "UNSET":
                continue
            parameter.default = "optional"
            annotation = str(parameter.annotation).replace(" | Unset", "")
            parameter.annotation = annotation
            for section in func.docstring.parsed if func.docstring else []:
                if section.kind is griffe.DocstringSectionKind.parameters:
                    for item in section.value:
                        if item.name == parameter.name:
                            item.annotation = annotation
                            item.value = "optional"

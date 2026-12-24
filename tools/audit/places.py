# What memos.py audits. It runs this file.

# (file, text, text with an audit). AUDIT(name) stands for the number of the audit.
EDITS = [
    # The workers of tsb-test keep their standard error to themselves.
    ("../testrunner/worker.blood", "    let results = read_batch(", """    for line in errors.lines() { if line.contains("audit: ") { let _ = dbg(line.clone()) } }
    let results = read_batch("""),
    ("checker.blood", "    pub changeable_answers: u64 = 0\n", "    pub changeable_answers: u64 = 0\n    pub audits: Audits = Audits {}\n"),
    ("members.blood", "    c.resolutions_started += 1\n    let start = c.find_resolution_cycle_start_index(target, property_name)\n",
     "    c.resolutions_started += 1\n    let start = c.find_resolution_cycle_start_index(target, property_name)\n"
     "    if start >= 0 { c.audits.circularities += 1 }\n"),
    ("access_alias.blood", "        c.alias_symbol_links.rows[links].referenced = true\n",
     "        if !c.alias_symbol_links.rows[links].referenced { c.audits.marked_aliases += 1 }\n        c.alias_symbol_links.rows[links].referenced = true\n"),

    # ---- Unions and intersections
    ("unions.blood", "        let known = c.union_results.get(key)\n", """        let known = c.union_results.get(key)
        // For a union with a union, the reference has a cache too.
        if known != 0 && !(c.len(types) == 2 && (c.type_flags(c.at(types, 0)) | c.type_flags(c.at(types, 1))) & TypeFlagsUnion != 0)
            && c.starts_audit(AUDIT(union_results)) {
            let again = c.get_whole_union(types, union_reduction, alias, origin)
            c.end_audit(AUDIT(union_results), known, again.i, types.i, union_reduction)
        }
"""),
    ("unions.blood", "        if t.some() { return t }\n    }\n    let type_set = c.type_buffers.pop() ?? []\n", """        if t.some() {
            if c.starts_audit(AUDIT(union_of_unreduced_pair)) {
                let again = c.get_whole_union(types, union_reduction, alias, origin)
                c.end_audit(AUDIT(union_of_unreduced_pair), t.i, again.i, c.at(types, 0).i, c.at(types, 1).i)
            }
            return t
        }
    }
    c.get_whole_union(types, union_reduction, alias, origin)
}
fn Checker.get_whole_union(mut c: Checker, types: List<Type>, union_reduction: u32, alias: TypeAlias, origin: Type) -> Type {
    let type_set = c.type_buffers.pop() ?? []
"""),
    ("unions_intersect.blood", "    let known = c.intersection_results.get(key)\n", """    let known = c.intersection_results.get(key)
    if known != 0 && c.starts_audit(AUDIT(intersection_results)) {
        let again = c.intersection_of_set(c.vec(types), flags, alias)
        c.end_audit(AUDIT(intersection_results), known, again.i, types.i, flags)
    }
"""),
    ("unions_intersect.blood", "        return if known.some() { known } else { c.make_intersection([a, b], ObjectFlagsNone, key_types, flags, alias) }\n",
     """        let made = if known.some() { known } else { c.make_intersection([a, b], ObjectFlagsNone, key_types, flags, alias) }
        if c.starts_audit(AUDIT(intersection_of_two)) {
            let again = c.intersection_of_set([a, b], flags, alias)
            c.end_audit(AUDIT(intersection_of_two), made.i, again.i, a.i, b.i)
        }
        return made
"""),
    ("unions_intersect.blood", "        return c.intersection_of_literals(regular_a, regular_b)\n", """        let made = c.intersection_of_literals(regular_a, regular_b)
        if c.starts_audit(AUDIT(intersection_of_literals)) {
            let again = c.intersection_of_set([a, b], flags, alias)
            c.end_audit(AUDIT(intersection_of_literals), made.i, again.i, a.i, b.i)
        }
        return made
"""),
    ("unions_intersect.blood", "        return c.get_regular_type_of_literal_type(types[0])\n    }\n    c.intersection_of_list(c.list(types), flags, alias)\n",
     """        let made = c.get_regular_type_of_literal_type(types[0])
        if c.starts_audit(AUDIT(intersection_of_one)) {
            let again = c.intersection_of_set(types, flags, alias)
            c.end_audit(AUDIT(intersection_of_one), made.i, again.i, types[0].i, flags)
        }
        return made
    }
    c.intersection_of_list(c.list(types), flags, alias)
"""),
    ("instantiate.blood", "&& c.some_property_reduces_to_never(t) {",
     "&& c.audit_reduction(AUDIT(reduction_of_intersections), AUDIT(some_property_reduces_to_never), t) {"),

    ("members_union_property.blood", "            let reduced = c.get_union_or_intersection_property(t, name, true)\n", """            let is_audited = c.starts_audit(AUDIT(reduced_property_made_later))
            let reduced = c.get_union_or_intersection_property(t, name, true)
            if is_audited { c.end_audit(AUDIT(reduced_property_made_later), 0, 0, t.i, name.i) }
"""),

    # ---- Members
    ("members_mapped_union.blood", "        c.copy_mapped_members(t, model)\n        return\n    }\n    // Resolve upfront", """        c.copy_mapped_members(t, model)
        c.audit_mapped_members(AUDIT(mapped_members_models), t)
        return
    }
    // Resolve upfront"""),
    ("members_mapped_union.blood", "        if known.some() {\n            c.copy_mapped_members(t, known)\n", """        if known.some() && !c.is_auditing(AUDIT(mapped_types_by_members)) && !c.is_auditing(AUDIT(mapped_members_models)) {
            c.copy_mapped_members(t, known)
            c.audit_mapped_members(AUDIT(mapped_types_by_members), t)
"""),
    ("members_mapped_union.blood", "    let key = c.mapped_members_key(t)\n    if key != 0 {\n", """    let key = if c.is_auditing(AUDIT(mapped_members_keys)) { 0 } else {
        c.audit_mapped_members_key(AUDIT(mapped_members_keys), t)
        c.mapped_members_key(t)
    }
    if key != 0 {
"""),
    ("members_mapped_union.blood", "    if model.some() {\n        c.copy_mapped_members", "    if model.some() && !c.is_auditing(AUDIT(mapped_types_by_members)) && !c.is_auditing(AUDIT(mapped_members_models)) {\n        c.copy_mapped_members"),
    ("members.blood", "    if !known.nil() && c.layout_declared_count(known) == c.a.table_len(c.interface_declared_members(source)) { return known }\n",
     """    if !known.nil() && c.layout_declared_count(known) == c.a.table_len(c.interface_declared_members(source)) {
        c.audit_layout(AUDIT(single_base_layouts), known, source, base_types)
        return known
    }
"""),
    ("members.blood", "            layout = MemberLayout { i: c.member_layout_cache.get(shared_key) }\n", """            layout = MemberLayout { i: c.member_layout_cache.get(shared_key) }
            if !layout.nil() { c.audit_layout(AUDIT(layouts_of_models), layout, source, base_types) }
"""),
    ("members.blood", "&& !c.list_properties_of_resolved_types(t) {", "&& !c.audit_listed_properties(AUDIT(listed_properties), t) {"),
    ("members.blood", "        if !skip_object_function_property_augment && c.may_be_global_member(name) { return c.get_property_of_union_or_intersection_type(t, name, false) }\n",
     """        if !skip_object_function_property_augment {
            if c.may_be_global_member(name) { return c.get_property_of_union_or_intersection_type(t, name, false) }
            if c.starts_audit(AUDIT(names_of_no_object)) {
                let again = c.get_property_of_union_or_intersection_type(t, name, false)
                c.end_audit(AUDIT(names_of_no_object), 0, again.i, t.i, name.i)
            }
        }
"""),
    ("members.blood", "    if names == 0 { c.collect_global_member_names(t, which) } else if names & member_name_bit(name) == 0 { return NIL_SYMBOL }\n",
     """    if names == 0 { c.collect_global_member_names(t, which) } else if names & member_name_bit(name) == 0 {
        if c.starts_audit(AUDIT(global_member_names)) {
            let again = c.get_property_of_object_type(t, name)
            c.end_audit(AUDIT(global_member_names), 0, again.i, t.i, name.i)
        }
        return NIL_SYMBOL
    }
"""),
    ("structured.blood", "    c.lazy_members[first + index] = member\n", """    if source.slot != 0 && c.starts_audit(AUDIT(member_sources)) {
        let again = c.get_property_of_type(c.at(state.base_types, source.base - 1), c.a.table_name_at(state.names, index))
        c.end_audit(AUDIT(member_sources), member.i, again.i, c.at(state.base_types, source.base - 1).i, index)
    }
    c.lazy_members[first + index] = member
"""),
    ("members_optional.blood", "    if known != 0 { return Type { i: known } }\n    let optional =", """    if known != 0 {
        if c.starts_audit(AUDIT(optional_types)) {
            let again = c.get_union_type(c.list([t, missing_or_undefined]))
            c.end_audit(AUDIT(optional_types), known, again.i, t.i, 0)
        }
        return Type { i: known }
    }
    let optional ="""),
    ("members_optional.blood", "    if known != 0 { return Type { i: known } }\n    let made =", """    if known != 0 {
        if c.starts_audit(AUDIT(non_nullable_types)) {
            let again = c.get_adjusted_type_with_facts(t, TypeFactsNEUndefinedOrNull)
            c.end_audit(AUDIT(non_nullable_types), known, again.i, t.i, 0)
        }
        return Type { i: known }
    }
    let made ="""),

    # ---- Relations
    ("relater.blood", "    if known != 0 { known } else { c.make_recursion_key(t) }\n", """    if known != 0 && c.starts_audit(AUDIT(recursion_keys)) {
        let again = c.make_recursion_key(t)
        c.end_audit(AUDIT(recursion_keys), known, again, t.i, 0)
    }
    if known != 0 { known } else { c.make_recursion_key(t) }
"""),
    ("relater.blood", "    let key = c.recursion_key(t)\n    let top = stack.len() - 1\n", """    let order = c.plan_audit(AUDIT(nested_types))
    if order == REFERENCE_FIRST {
        c.begin_audit(AUDIT(nested_types))
        let again = c.is_deeply_nested_before(t, stack, max_depth)
        c.reference_is_done()
        let now = c.is_deeply_nested_in_stack(t, mut stack, max_depth)
        c.end_audit(AUDIT(nested_types), if now { 1 } else { 0 }, if again { 1 } else { 0 }, t.i, max_depth)
        return now
    }
    c.is_deeply_nested_in_stack(t, mut stack, max_depth)
}
fn Checker.is_deeply_nested_in_stack(mut c: Checker, t: Type, mut stack: Vec<Stacked>, max_depth: u32) -> bool {
    let key = c.recursion_key(t)
    let top = stack.len() - 1
"""),
    ("relater.blood", "        if below & bits == 0 { return false }\n", """        if below & bits == 0 {
            if c.starts_audit(AUDIT(stacked_keys)) {
                let again = c.is_key_deeply_nested(key, mut stack, max_depth)
                c.end_audit(AUDIT(stacked_keys), 0, if again { 1 } else { 0 }, t.i, max_depth)
            }
            return false
        }
"""),
    ("relater.blood", "        if result != TernaryFalse && !(known && c.len(c.structured_call_signatures(target)) == 0) {\n",
     """        if known && result != TernaryFalse && c.starts_audit(AUDIT(targets_without_signatures)) {
            let again = TernaryTrue
            if c.len(c.structured_call_signatures(target)) == 0 { again &= c.signatures_related_to(mut r, source, target, SignatureKindCall, false, intersection_state) }
            if c.len(c.structured_construct_signatures(target)) == 0 { again &= c.signatures_related_to(mut r, source, target, SignatureKindConstruct, false, intersection_state) }
            if c.len(c.structured_index_infos(target)) == 0 { again &= c.index_signatures_related_to(mut r, source, target, source_is_primitive, false, intersection_state) }
            c.end_audit(AUDIT(targets_without_signatures), TernaryTrue.to_u32(), again.to_u32(), source.i, target.i)
        }
        if result != TernaryFalse && !(known && c.len(c.structured_call_signatures(target)) == 0) {
"""),
    ("relater.blood", "    // Between two structured types only unions can be simply related.\n    if (s | t) & ~", """    if (s | t) & ~(TypeFlagsStructuredOrInstantiable & ~TypeFlagsUnion) == 0 && c.starts_audit(AUDIT(structured_pairs)) {
        let again = c.is_simply_related(mut r, source, target, false)
        c.end_audit(AUDIT(structured_pairs), 0, if again { 1 } else { 0 }, source.i, target.i)
    }
    // Between two structured types only unions can be simply related.
    if (s | t) & ~"""),
    ("relater_members.blood", "            if source_prop.nil() { source_prop = c.get_property_of_type(source, c.a.sym_name(target_prop)) }\n",
     """            if source_prop.some() && c.starts_audit(AUDIT(found_properties)) {
                let again = c.get_property_of_type(source, c.a.sym_name(target_prop))
                c.end_audit(AUDIT(found_properties), source_prop.i, again.i, source.i, target_prop.i)
            }
            if source_prop.nil() { source_prop = c.get_property_of_type(source, c.a.sym_name(target_prop)) }
"""),
    ("relater_members.blood", "pub fn Checker.is_weak_type(mut c: Checker, t: Type) -> bool { c.type_object_flags(t) & ObjectFlagsIsNotWeak == 0 && c.has_weak_members(t) }\n",
     """pub fn Checker.is_weak_type(mut c: Checker, t: Type) -> bool {
    if c.type_object_flags(t) & ObjectFlagsIsNotWeak != 0 && c.starts_audit(AUDIT(not_weak_types)) {
        let again = c.has_weak_members(t)
        c.end_audit(AUDIT(not_weak_types), 0, if again { 1 } else { 0 }, t.i, 0)
    }
    c.type_object_flags(t) & ObjectFlagsIsNotWeak == 0 && c.has_weak_members(t)
}
"""),
    ("access_constraints.blood", "    if known != 0 { return known }\n    let flags = 0u32\n    let types = c.union_types(t)\n",
     """    if known != 0 && !c.is_auditing(AUDIT(constituent_flags)) {
        if c.starts_audit(AUDIT(constituent_flags)) {
            let again = c.constituent_flags(t)
            c.end_audit(AUDIT(constituent_flags), known, again, t.i, 0)
        }
        return known
    }
    let flags = 0u32
    let types = c.union_types(t)
"""),
    ("access_constraints.blood", "        c.set_type_resolved_base_constraint(t, t)\n        return t\n", """        if !c.is_auditing(AUDIT(base_constraints_of_objects)) {
            c.set_type_resolved_base_constraint(t, t)
            if c.starts_audit(AUDIT(base_constraints_of_objects)) {
                c.set_type_resolved_base_constraint(t, NIL_TYPE)
                let again = c.resolve_base_constraint(t, mut stack)
                c.set_type_resolved_base_constraint(t, t)
                c.end_audit(AUDIT(base_constraints_of_objects), t.i, again.i, t.i, stack.len().to_u32())
            }
            return t
        }
"""),

    # ---- Names, symbols and modules
    ("symbols.blood", "    if !is_type_only {\n        let known = c.exports_walked_before(mut v, symbol)\n        if known.some() { return known }\n", """\
    if !is_type_only && !c.is_auditing(AUDIT(walked_exports)) {
        let visited = v.visited_symbols.len()
        let known = c.exports_walked_before(mut v, symbol)
        if known.some() {
            c.audit_walked_exports(AUDIT(walked_exports), v, visited, symbol, known)
            return known
        }
"""),
    ("symbols_modules.blood", "    if module.some() { return module }\n    let ignore_errors = ignore_errors\n", """    if module.some() && !c.is_auditing(AUDIT(specifier_modules)) {
        if c.starts_audit(AUDIT(specifier_modules)) {
            let again = c.resolve_external_module_name(location, module_reference_expression, ignore_errors, import_attributes_type)
            c.end_audit(AUDIT(specifier_modules), module.i, again.i, location.i, module_reference_expression.i)
        }
        return module
    }
    let ignore_errors = ignore_errors
"""),
    ("expressions_object.blood", "            return symbol\n        }\n    }\n    // Flow analysis asks", """            if c.starts_audit(AUDIT(resolved_value_names)) {
                let again = c.resolve_entity_name(name, SymbolFlagsValue, true, false, NIL)
                c.end_audit(AUDIT(resolved_value_names), symbol.i, again.i, name.i, known.i)
            }
            return symbol
        }
    }
    // Flow analysis asks"""),
    ("expressions_object.blood", "    if found.some() { return if found == c.unknown_symbol { NIL_SYMBOL } else { found } }\n", """    if found.some() {
        if c.starts_audit(AUDIT(value_names)) {
            let again = c.resolve_entity_name(name, SymbolFlagsValue, true, false, NIL)
            c.end_audit(AUDIT(value_names), found.i, or_else(again, c.unknown_symbol).i, name.i, 0)
        }
        return if found == c.unknown_symbol { NIL_SYMBOL } else { found }
    }
"""),
    ("errors.blood", "    if known & AnswerPropertyAsked != 0 { known } else { c.find_property_answers(prop) }\n", """    if known & AnswerPropertyAsked != 0 && c.starts_audit(AUDIT(property_answers)) {
        let again = c.find_property_answers(prop)
        c.end_audit(AUDIT(property_answers), known, again, prop.i, 0)
    }
    if known & AnswerPropertyAsked != 0 { known } else { c.find_property_answers(prop) }
"""),
    ("errors.blood", "    if c.symbol_answers.get(symbol.i) & AnswerCleanReference != 0 { return NIL_SYMBOL }\n", """    if c.symbol_answers.get(symbol.i) & AnswerCleanReference != 0 {
        if c.starts_audit(AUDIT(clean_references)) {
            let again = c.find_deprecated_target_worker(symbol, location)
            c.end_audit(AUDIT(clean_references), 0, again.i, symbol.i, location.i)
        }
        return NIL_SYMBOL
    }
"""),
    ("errors.blood", "    if known & (AnswerNotDeprecated | AnswerDeprecated) != 0 { return known & AnswerDeprecated != 0 }\n", """    if known & (AnswerNotDeprecated | AnswerDeprecated) != 0 {
        if c.starts_audit(AUDIT(deprecated_symbols)) {
            let again = c.is_deprecated_symbol_worker(symbol)
            c.end_audit(AUDIT(deprecated_symbols), known & AnswerDeprecated, if again { AnswerDeprecated } else { 0 }, symbol.i, 0)
        }
        return known & AnswerDeprecated != 0
    }
"""),
    ("symbols_names.blood", "        && !c.is_alias_known_to_have_value(result) && !c.a.is_valid_type_only_alias_use_site(error_location) {\n",
     "        && !c.is_audited_alias_with_value(AUDIT(aliases_with_values), result) && !c.a.is_valid_type_only_alias_use_site(error_location) {\n"),

    # ---- Expressions and calls
    ("calls_overload.blood", "    if known != 0 { return List { i: known } }\n", """    if known != 0 {
        if c.starts_audit(AUDIT(reordered_candidates)) {
            let again = c.reorder_candidates_worker(signatures, 0)
            c.end_audit(AUDIT(reordered_candidates), known, again.i, signatures.i, 0)
        }
        return List { i: known }
    }
"""),
    ("contextual_decorators.blood", "    c.last_spread_index\n", """    if c.starts_audit(AUDIT(last_spread_index)) {
        let again = c.find_spread_argument(args)
        c.end_audit(AUDIT(last_spread_index), (c.last_spread_index + 1).to_u32(), (again + 1).to_u32(), args.i, 0)
    }
    c.last_spread_index
"""),
    ("expressions_access.blood", "    if declaration_container.nil() {\n", """    if declaration_container.some() && c.starts_audit(AUDIT(declaration_containers)) {
        let again = c.get_control_flow_container(declaration)
        c.end_audit(AUDIT(declaration_containers), declaration_container.i, again.i, declaration.i, 0)
    }
    if declaration_container.nil() {
"""),
    ("expressions_object.blood", "    let is_readonly = if part.const_context != 0 { part.const_context == 2 } else { c.is_const_context(node) }\n",
     """    let is_readonly = if part.const_context != 0 { part.const_context == 2 } else { c.is_const_context(node) }
    if part.const_context != 0 { c.audit_const_context(AUDIT(const_context_of_literal), node, is_readonly) }
"""),
    ("expressions_object.blood", "    if known != 0 { return known == 2 }\n", """    if known != 0 {
        c.audit_const_context(AUDIT(const_contexts), node, known == 2)
        return known == 2
    }
"""),
    ("expressions_object.blood", "    let contextual_type = if context.known { context.contextual_type } else { c.get_contextual_type(node, ContextFlagsNone) }\n",
     """    let contextual_type = if context.known { context.contextual_type } else { c.get_contextual_type(node, ContextFlagsNone) }
    if context.known && c.starts_audit(AUDIT(contextual_type_of_const_context)) {
        let again = c.get_contextual_type(node, ContextFlagsNone)
        c.end_audit(AUDIT(contextual_type_of_const_context), contextual_type.i, again.i, node.i, 0)
    }
"""),

    # ---- Control flow
    ("flow.blood", "                if other && r.x != 0 { flow = r.antecedent; continue }\n", """                if other && r.x != 0 {
                    if c.starts_audit(AUDIT(skipped_assignments)) {
                        let again = c.get_type_at_flow_assignment(mut f, flow)
                        c.end_audit(AUDIT(skipped_assignments), 0, again.t.i, f.reference.i, r.node.i)
                    }
                    flow = r.antecedent
                    continue
                }
"""),
    ("flow.blood", "            } else if f.is_unconcerned(c.names_at_flow_node(flow, r)) {\n", """            } else if f.is_unconcerned({ c.audit_names_at_flow_node(AUDIT(names_at_flow_nodes), mut f, flow); c.names_at_flow_node(flow, r) }) {
                if c.starts_audit(AUDIT(skipped_conditions)) {
                    let again = c.narrow_declared_type_at(mut f, flow)
                    c.end_audit(AUDIT(skipped_conditions), f.declared_type.i, again.i, f.reference.i, r.node.i)
                }
"""),
    ("flow_references.blood", "        if may_hold_assignment_target(parent_kind) { c.mark_assignment(node) }\n", """        if may_hold_assignment_target(parent_kind) { c.mark_assignment(node) } else if c.starts_audit(AUDIT(unmarked_assignments)) {
            let again = c.find_assignment_target_kind(node)
            c.end_audit(AUDIT(unmarked_assignments), AssignmentKindNone, again, node.i, 0)
        }
"""),

    # ---- Instantiation, inference and type nodes
    ("instantiate.blood", "    if type_parameters.nil() { type_parameters = c.get_outer_type_parameters_of_target(t, target) }\n", """    if type_parameters.some() && c.starts_audit(AUDIT(outer_type_parameters)) {
        let again = c.type_node_links.rows[c.type_node_links.at(c.get_declaration_to_instantiate(t).i)].outer_type_parameters
        c.end_audit(AUDIT(outer_type_parameters), type_parameters.i, again.i, t.i, target.i)
    }
    if type_parameters.nil() { type_parameters = c.get_outer_type_parameters_of_target(t, target) }
"""),
    ("inference.blood", "    if known != .Unknown { known == .True } else { c.find_type_parameter_default(tp) }\n", """    if known != .Unknown && c.starts_audit(AUDIT(type_parameter_defaults)) {
        let again = c.declares_type_parameter_default(tp)
        c.end_audit(AUDIT(type_parameter_defaults), if known == .True { 1 } else { 0 }, if again { 1 } else { 0 }, tp.i, 0)
    }
    if known != .Unknown { known == .True } else { c.find_type_parameter_default(tp) }
"""),
    ("typenodes_conditional.blood", "    let known = c.root_declared_true_type(root)\n", """    let known = c.root_declared_true_type(root)
    if known.some() && c.starts_audit(AUDIT(declared_true_types)) {
        let again = c.get_type_from_type_node(c.a.true_type(c.root_node(root)))
        c.end_audit(AUDIT(declared_true_types), known.i, again.i, root.i, 0)
    }
"""),
    ("typenodes_conditional.blood", "    let known = c.root_declared_false_type(root)\n", """    let known = c.root_declared_false_type(root)
    if known.some() && c.starts_audit(AUDIT(declared_false_types)) {
        let again = c.get_type_from_type_node(c.a.false_type(c.root_node(root)))
        c.end_audit(AUDIT(declared_false_types), known.i, again.i, root.i, 0)
    }
"""),
    ("infer_memo.blood", "    if row != 0 { return c.repeat_inference_walk(n.inferences, row.to_u64() - 1) }\n", """    if row != 0 {
        if c.starts_audit(AUDIT(inference_walks)) {
            n.cleared = false
            c.infer_from_types(mut n, source, target)
            let walk = c.inference_memo.walks[row.to_u64() - 1]
            let wrong = if walk.cleared == n.cleared { 0u32 } else { 1u32 }
            for i in 0..c.len(n.inferences) {
                let info = c.inferences[c.at(n.inferences, i).i]
                let outcome = c.inference_memo.outcomes[walk.outcomes + i.to_u64()]
                if outcome.candidates != info.candidates || outcome.contra_candidates != info.contra_candidates { wrong |= 2 }
                if outcome.priority != info.priority || outcome.top_level != info.top_level { wrong |= 4 }
            }
            c.end_audit(AUDIT(inference_walks), 0, wrong, source.i, target.i)
            return
        }
        return c.repeat_inference_walk(n.inferences, row.to_u64() - 1)
    }
"""),
    ("infer_memo.blood", "    if known != 0 { return known == 2 }\n", """    if known != 0 {
        if c.starts_audit(AUDIT(unrelated_pairs)) {
            let again = c.object_types_definitely_unrelated(source, target)
            c.end_audit(AUDIT(unrelated_pairs), known, if again { 2 } else { 1 }, source.i, target.i)
        }
        return known == 2
    }
"""),
]

# Private functions that audits in other files call.
VISIBLE = [
    "get_shared_layouts", "mapped_members_key", "names_at_flow_node",
    "find_assignment_target_kind", "should_normalize_intersection", "visit_exports", "is_alias_known_to_have_value", "const_context", "find_member_layout", "instantiate_type_with_new_mapper",
    "search_and_instantiate_with_active_mapper", "is_type_parameter_referenced_above",
]

# Functions with a short way since BASE. `when`: a condition for the audit. `base`: the name in BASE. `mask`: the bits of the answer that count.
WRAPPED = {name: {} for name in """
    is_this_property_access_in_constructor should_defer_indexed_access_type should_mark_identifier_alias_referenced
    mark_identifier_alias_referenced mark_property_alias_referenced get_base_constraint_of_type is_unknown_like_union_type
    get_normalized_type get_simplified_type get_modifiers_type_from_mapped_type get_contextual_call_signature is_arity_smaller
    get_effective_check_node has_correct_type_argument_arity get_contextual_type_for_element_expression get_actual_type_variable
    is_function_object_type is_context_sensitive get_control_flow_container is_in_ambient_or_type_node
    is_method_access_for_call is_same_scoped_binding_element has_readonly_assignment_declaration
    is_in_property_initializer_or_class_static_block is_readonly_symbol is_spreadable_property is_const_type_variable
    is_valid_const_assertion_argument is_evolving_array_operation_target is_reachable_flow_node
    get_candidate_discriminant_property_access get_discriminant_property_access is_matching_constructor_reference narrow_type
    get_reference_candidate get_reference_root is_matching_reference optional_chain_contains_reference get_effects_signature
    contains_type_parameter_reference get_apparent_type_of_mapped_type get_reduced_apparent_type get_reduced_type
    get_constraint_type_from_mapped_type get_name_type_from_mapped_type get_template_type_from_mapped_type get_type_arguments
    is_mapped_type_with_keyof_constraint_declaration symbol_is_value_ex is_type_reference_with_generic_arguments
    get_type_instantiation_key find_resolution_cycle_start_index get_index_infos_of_structured_type
    get_signatures_of_structured_type get_layout_properties_of_type get_properties_of_object_type get_property_of_type_ex
    get_constraint_of_type_parameter get_combined_node_flags_cached is_type_identical_to
    get_effective_rest_type get_parameter_count get_type_predicate_of_signature is_resolving_return_type_of_signature
    try_get_type_at_position is_type_matched_by_template_literal_type get_effective_constraint_of_intersection
    get_declaration_of_alias_symbol get_late_bound_symbol get_type_of_symbol get_non_missing_type_of_symbol get_symbol lookup_name_in
    is_block_scoped_name_declared_before_use is_only_importable_as_default get_non_distributed_type_parameter
    get_distributed_type_parameter get_generic_object_flags is_generic_mapped_type get_regular_type_of_literal_type is_literal_type
    is_empty_anonymous_object_type get_assignment_target_kind get_enclosing_container get_property_name_from_type is_optional_parameter
    is_reserved_member_name is_static_private_identifier_property compare_nodes compare_type_names compare_types
    get_union_or_evolving_array_type  get_cross_product_intersections
    get_literal_type_from_property infer_from_literal_parts_to_template_literal get_erased_signature
    get_inference_info_for_type is_from_inference_blocked_source remove_type get_rest_type filter_type_by get_named_members
    type_has_call_or_construct_signatures get_contextual_type get_covariant_inference mark_linked_references mark_alias_referenced
    get_true_type_from_conditional_type get_false_type_from_conditional_type get_inferred_true_type_from_conditional_type
    get_conditional_type_instantiation
""".split()} | {
    "is_type_related_to": {},
    "is_simple_type_related_to_worker": {"when": "out == NO_OUT"},
    "is_string_index_signature_only_type": {"base": "is_string_index_signature_only_type_worker"},
    "get_type_facts_worker": {"mask": "caller_only_needs"},
    "get_conditional_flow_type_of_type": {},
    "get_object_type_instantiation": {},
    "instantiate_type_with_alias": {"base": ""},
    "get_type_of_parameter": {"base": ""},
    "find_in_scopes": {"own": "w", "same": "x.refused == y.refused && x.last_self_reference_location == y.last_self_reference_location"
                       " && x.property_with_invalid_initializer == y.property_with_invalid_initializer && x.last_location == y.last_location"
                       " && x.associated_declaration == y.associated_declaration"
                       " && (x.associated_declaration.nil() || x.within_deferred_context == y.within_deferred_context)"},
    "remove_string_literals_matched_by_template_literals": {"own": "types", "same": "x == y"},
}

# The same for the second half. audit.blood.txt calls old versions of the first two, so both halves have those.
WRAPPED_TOO = {name: {} for name in """
    get_narrowable_type_for_reference get_contextual_type_for_object_literal_element
    get_apparent_type_of_contextual_type get_indexed_access_type_or_undefined get_property_type_for_index_type
    get_target_of_module_default get_type_predicate_argument
    mark_property_as_referenced get_regular_type_of_object_literal get_spread_type
    get_intersection_type_ex get_union_type_ex get_type_without_signatures resolve_entity_name
    get_apparent_type_worker get_reduced_type_worker get_non_nullable_type get_optional_type get_contextual_type_for_argument
    get_resolved_symbol get_type_from_type_node_worker is_mapped_type_generic_indexed_access
    get_write_type_of_symbol finalize_evolving_array_type narrow_type_by_binary_expression
    narrow_type_by_switch_clause create_type_reference_ex try_merge_union_of_object_type_and_empty_object
    get_mapped_type_constituent_instantiation get_type_parameter_from_mapped_type get_instantiation_expression_type
    instantiate_signature_ex
""".split()} | {
    "contains_type_parameter_reference": {},
    "instantiate_type_with_alias": {"base": ""},
    "possibly_referenced_type_parameters": {"base": ""},
}

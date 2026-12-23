// Showing a reference to a class looks up the global iterable types, even when the class has no type parameters.
class Empty {
    constructor() {
        this.missing;
    }
}
export default Empty;

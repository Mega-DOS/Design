# Keep service recovery with the service

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Decision for [Design #38](https://github.com/Mega-DOS/Design/issues/38).** The first console write has to work before name lookup, storage or a launcher. Start the [Executive supervisor](../specs/10-executive-and-dos.md#two-stages-of-startup) directly and preselect the read-only volume and file services together. Loading the volume service from its own filesystem would put another volume reader and block authorization path in the file service. Loading the entire Executive up front would increase the loader's responsibilities.

Keep job control independent of launch. A service failure can cost a session. Having the supervisor inherit every application and reconstruct the failed job table would duplicate job control in the recovery path. Instead give the supervisor bounded authority to replace processes. Let each service interpret its own [optional retained state](../specs/10-executive-and-dos.md#service-replacement). The cost includes resident recovery images, protected control paths and simultaneous old and new state during publication. Loss of the supervisor itself requires boot recovery.

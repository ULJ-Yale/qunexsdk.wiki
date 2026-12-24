# QuNex container versioning

Just like the QuNex suite, the QuNex container uses the semantic versioning: MAJOR.MINOR.PATCH (see [(link)](Development-information) for details). The QuNex container version tag should match the version tag of the QuNex suite incorporated in the container. If QuNex container code changes while the QuNex suite code remains the same (e.g. the HCP pipelines or FSL included in the container is upgraded) then a letter is appended to the QuNex container tag, for example the tag `0.61.9` becomes `0.61.9a`. With the release of the next QuNex suite version (e.g. `0.61.10`) the appended letter is removed and the container is again tagged with the same tag as the suite.

# Adding or updating a tool

A tool that QuNex calls is described in several places. Change them together:

1. The container, in the `qunexdocker` repository:
    * A neuroimaging tool gets a `RUN` step in `qunex_tools.dockerfile`. It is installed into `/opt/<tool>/<tool>-<version>`, with the link `/opt/<tool>/<tool>` to it, as QuNex looks for it there.
    * A Python package is pinned in `requirements.txt`. The build fails when its requirements conflict with the other pins.
    * Add a line to `CHANGELOG.md`.
2. The environment, in the `qunex` repository:
    * `env/qunex_environment.sh` sets the variable with the folder of the tool (such as `MRTRIXDIR`), puts its programs on `PATH`, and lists the variable in `ENVVARIABLES`.
    * `env/qunex_env_status.sh` reports the folder, the program and its version.
3. The list of tools and versions in the QuNex wiki, on the `Overview-QuNexContainer` page.

Check the licence of the tool, and keep its licence file next to it in the image.

Building all the layers takes long, so first try the new step on its own, in a throwaway image that starts from the local image of the layer:

``` bash
# -- Dockerfile with only: FROM qunex/qunex_tools:debian13 and the new RUN step
docker build -t qunex_tool_test .

# -- Remove the image when done
docker rmi qunex_tool_test
```

# Docker container build & tag

``` bash
# -- Run docker build using the desired final layer docker file (here qunex_suite.dockerfile)
TAG=<QuNex version tag>
DOCKER_BUILDKIT=1 docker build --no-cache -f qunex_suite.dockerfile -t docker.io/qunex/qunex_suite:${TAG} .

# -- Push the version
docker push docker.io/qunex/qunex_suite:${TAG}

# -- Tag as latest
docker tag docker.io/qunex/qunex_suite:${TAG} docker.io/qunex/qunex_suite:latest
```

# Singularity / Apptainer container build

General:

``` bash
# -- Set tag
TAG=<QuNex version tag>

# -- Build
apptainer build qunex_suite-${TAG}.sif docker://qunex/qunex_suite:${TAG}

# -- Move to Apptainer (Singularity) folder
mv qunex_suite-${TAG}.sif $QX_CONTAINERS/qunex_suite-${TAG}.sif

# -- Tag as latest
ln -sf $QX_CONTAINERS/qunex_suite-${TAG}.sif $QX_CONTAINERS/qunex_suite-latest.sif
```

Using local Docker registry:
``` bash
# -- Set tag
TAG=<QuNex version tag>

# -- Save docker image to a local file
docker save qunex/qunex_suite:${TAG} -o qunex_suite-${TAG}.tar

# -- Build sif
apptainer build qunex_suite-${TAG}.sif docker-archive://qunex_suite-${TAG}.tar

# -- Move to Apptainer (Singularity) folder
mv qunex_suite-${TAG}.sif $QX_CONTAINERS/qunex_suite-${TAG}.sif

# -- Remove the local tar
rm qunex_suite-${TAG}.tar

# -- Tag as latest
ln -sf $QX_CONTAINERS/qunex_suite-${TAG}.sif $QX_CONTAINERS/qunex_suite-latest.sif
```

---

On Grace:

``` bash
# -- Log in to Grace
ssh <netID>@grace.hpc.yale.edu

# -- Switch to a compute node
srun --pty -p day -C cascadelake -c40 --mem=128GB -t8:00:00 bash

# -- Set scratch dir to a location with enough space
SCRATCH_DIR=/home/`whoami`/palmer_scratch
cd ${SCRATCH_DIR}
export APPTAINER_TMPDIR=${SCRATCH_DIR}/apptainer
export APPTAINER_CACHEDIR=${SCRATCH_DIR}/apptainer

# -- Set tag
TAG=<QuNex version tag>

# -- Build
apptainer build qunex_suite-${TAG}.sif docker://qunex/qunex_suite:${TAG}

# -- Move to Apptainer (Singularity) folder on grace
mv qunex_suite-${TAG}.sif ${QX_CONTAINERS}/qunex_suite-${TAG}.sif
```

# Docker container build & tag a legacy version

First, you need to prepare `qunex_update.dockerfile` by specifying the starting container version, the QuNex branch to use and the library submodule branch to use. Next execute the code below.

``` bash
# -- Log into dev server
ssh <netID>@10.5.38.115

# -- Run docker build using the desired final layer docker file (here qunex_suite.dockerfile)
TAG=<QuNex version tag>
DOCKER_BUILDKIT=1 docker build --no-cache -f qunex_update.dockerfile -t docker.io/qunex/qunex_suite:${TAG} .

# -- Push the version
docker push docker.io/qunex/qunex_suite:${TAG}
```

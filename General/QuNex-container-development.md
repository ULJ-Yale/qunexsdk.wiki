The QuNex container framework supports both Apptainer (previously Singularity) and Docker deployments. Below is a brief overview of steps for how to build and tag a new container against a Docker registry. For any container development questions please email [zailyn.tamayo@yale.edu](mailto:zailyn.tamayo@yale.edu).

# QuNex container versioning

Just like the QuNex suite, the QuNex container uses the semantic versioning: MAJOR.MINOR.PATCH (see [(link)](../General/DevInformation) for details). The QuNex container version tag should match the version tag of the QuNex suite incorporated in the container. If QuNex container code changes while the QuNex suite code remains the same (e.g. the HCP pipelines or FSL included in the container is upgraded) then a letter is appended to the QuNex container tag, for example the tag `0.61.9` becomes `0.61.9a`. With the release of the next QuNex suite version (e.g. `0.61.10`) the appended letter is removed and the container is again tagged with the same tag as the suite.

# Docker container build & tag on the dev server

``` bash
# -- Log into dev server
ssh <netID>@10.5.38.115

# -- Run docker build using the desired final layer docker file (here dockerfile_qunex_suite)
TAG=<QuNex version tag>
DOCKER_BUILDKIT=1 docker build --no-cache -f dockerfile_qunex_suite -t docker.io/qunex/qunex_suite:${TAG} .

# -- Make sure that you are logged into the relevant docker registry
docker login docker.io

# -- Push the version
docker push docker.io/qunex/qunex_suite:${TAG}
```

# Apptainer container build on Grace

Due to faster building speed, we usually do this on Grace, but this could be executed on the development server as well. After the image is built, the next step is usually its acceptance testing.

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

# -- Set Docker username
export APPTAINER_DOCKER_USERNAME=qunex
export APPTAINER_DOCKER_PASSWORD=<QuNex docker password>
apptainer build --docker-login qunex_suite-${TAG}.sif docker://qunex/qunex_suite:${TAG}

# -- Move to Apptainer (Singularity) folder on grace
mv qunex_suite-${TAG}.sif ${QX_CONTAINERS}/qunex_suite-${TAG}.sif

# -- At this point we usually AT the container, before publishing it.
```

# Push the Apptainer image to the GitLab repository

TODO: fix this when new location is set

This step is usually executed after acceptance test on the container image show no reasons for concern.

``` bash
# -- Log in to Grace
ssh <netID>@grace.hpc.yale.edu

# -- Switch to the compute node
srun --pty -p day -C cascadelake -c40 --mem=128GB -t8:00:00 bash

# -- Load git lfs and newer git
module load git-lfs/3.2.0
git lfs install
module load git/2.30.0-GCCcore-10.2.0-nodocs

# -- Go to scratch
SCRATCH_DIR=/home/`whoami`/palmer_scratch
cd ${SCRATCH_DIR}

# -- Clone the repository
git lfs clone git@gitlab.qunex.yale.edu:qunex/qunexcontainer.git
# use git lfs clone git@gitlab.qunex.yale.edu:qunexdev/qunexcontainer_dev.git for dev repository

# -- Go to the repository
cd qunexcontainer

# -- Increase the activitytimeout
git config --local lfs.activitytimeout 900

# -- Remove history and push
git checkout --orphan tmp-master
git branch -D master
git branch -m master
rm *.sif
git add -A
git commit -m "Removed the old container"
git push -f origin master

# -- Add the container
TAG=<QuNex version tag>
cp ${QX_CONTAINERS}/qunex_suite-${TAG}.sif .
git add -A
git commit -m "Updated the container version"
git push -f origin master
```

Git repository will become really big in size because it keeps some history, to clean this up, go to the repository on `GitLab -> Settings -> General -> Advanced -> Run housekeeping and Prune unreachable objects`.

# Docker container build & tag a legacy version

First, you need to prepare `dockerfile_qunex_update` by specifying the starting container version, the QuNex branch to use and the library submodule branch to use. Next execute the code below.

``` bash
# -- Log into dev server
ssh <netID>@10.5.38.115

# -- Run docker build using the desired final layer docker file (here dockerfile_qunex_suite)
TAG=<QuNex version tag>
DOCKER_BUILDKIT=1 docker build --no-cache -f dockerfile_qunex_update -t docker.io/qunex/qunex_suite:${TAG} .

# -- Make sure that you are logged into the relevant docker registry
docker login docker.io

# -- Push the version
docker push docker.io/qunex/qunex_suite:${TAG}
```

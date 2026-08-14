The QuNex container framework supports both Apptainer (previously Singularity) and Docker deployments. Below is a brief overview of steps for how to build and tag a new container against a Docker registry. For any container development questions please email [zailyn.tamayo@yale.edu](mailto:zailyn.tamayo@yale.edu).

# Publishing docker containers

Containers are simply pushed into the official QuNex docker hub:

``` bash
TAG=<QuNex version tag>
docker push docker.io/qunex/qunex_suite:${TAG}
docker push docker.io/qunex/qunex_suite:${TAG}_fs8
```

# Publishing singularity containers

Singularity/Apptainer .sif images are uploaded to MBLab's pooh server:

``` bash
USER=<pooh_username>
TAG=<QuNex version tag>
scp -O -P 52555 ${QX_CONTAINERS}/qunex_suite-${TAG}.sif ${USER}$@pooh.mblab.si:/volume1/web/jd/qunex/
scp -O -P 52555 ${QX_CONTAINERS}/qunex_suite-${TAG}_fs8.sif ${USER}@pooh.mblab.si:/volume1/web/jd/qunex/
```

# Publishing the qunex_container script

The `qunex_container` script is uploaded to MBLab's pooh server:

``` bash
USER=<pooh_username>
scp -O -P 52555 /opt/software/qunex/bin/qunex_container ${USER}@pooh.mblab.si:/volume1/web/jd/qunex/
```

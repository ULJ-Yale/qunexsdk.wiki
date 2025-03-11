# Server Information

* OS: **Centos 7**
* IP: **10.5.39.30**
* Instance Type: **AWS t3a.small with 50GB storage**
* HOSTNAME: **forum.qunex.yale.edu**

## AMI Information

See https://spinup.internal.yale.edu/space/1185/resource/spinup-000ffa.spinup.yale.edu/

## Viewing the logs

``` bash
cd /var/discourse
./launcher logs app
```

## Rebuilding the app

``` bash
sudo /var/discourse/launcher rebuild app
```
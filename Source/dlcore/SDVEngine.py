from dlcore.dataloader import dataloader
from dlcore.dlutilities import DlUtilities
from dlcore.arcgisProVersion import matchLayerFileVersion
from dlcore.ratingExport import findMurasters, inputCellSize
from template_logger import tlogger
from json import loads
import sqlite3
import os
import threading
import uuid
import xml.etree.ElementTree as ET

from datetime import datetime
from decimal import getcontext, Decimal, ROUND_HALF_UP
import config
disableMukeyWhereClause = config.get("disableMukeyWhereClause")
timeTrials = config.get("enableTimeTrials")

class RatingCancelledError(Exception):
    """Raised when the user cancels a rating before its table is written."""


class RatingUnavailableError(Exception):
    """Raised when the data cannot produce a rating. The message is shown to the user."""
try:
    import pandas as pd
except Exception as ex:
    pass
else:
    def runAggregation(request, isCancelled=None):
        databaseLocation = request["database"]
        aggregationRules = request["aggregationrules"]
        aggregationParameters = request["aggregationparameters"]
        try:
            if timeTrials:
                startTime = datetime.now()
            aggregationRules = sanitizeStrings(aggregationRules)
            aggregationParameters = sanitizeStrings(aggregationParameters)
            frame = fetchData(databaseLocation, aggregationRules, aggregationParameters)
            if isCancelled and isCancelled():
                raise RatingCancelledError("Rating cancelled.")
            # Stop early with a specific message when the attribute has no values at all.
            if isinstance(frame, pd.DataFrame) and len(frame) > 0 and frame["attributevalue"].isna().all():
                raise RatingUnavailableError(
                    "A rating can't be generated because all values are NULL in "
                    f"{aggregationRules['attributetablename']}.{aggregationRules['attributecolumnname']} "
                    "for this database."
                )
            frame = initiallyAggregateData(frame, aggregationRules, aggregationParameters)
            frame = reduceMultiples(frame, aggregationRules, aggregationParameters)
            if aggregationParameters['interpretnullsaszero']: frame = convertNullsToZeros(frame)
            frame = aggregateData(frame, aggregationRules, aggregationParameters)
            frame, reasons = finishForDisplay(frame, aggregationRules, aggregationParameters, databaseLocation)
            # Last chance to cancel: once the rating table is being written, the rating finishes.
            if isCancelled and isCancelled():
                raise RatingCancelledError("Rating cancelled.")
            ratingResult = generateRatingTable(
                frame,
                aggregationRules,
                aggregationParameters,
                databaseLocation,
                reasons
            )
            tablename = ratingResult["tablename"]
            ratingName = ratingResult["ratingname"]
            ratingColumn = ratingResult["ratingcolumn"]
            pctColumn = ratingResult["pctcolumn"]
            layerKinds = ratingResult["layerkinds"]
            inputCellSizeValue = ratingResult["inputcellsize"]
            mapsDirectory = ratingResult["mapsdirectory"]
            databasePath = ratingResult["databasepath"]
            message = ""
            #Drop columns that are not needed for the response.
            frame.drop(['mukey', 'areaname'], axis='columns', inplace=True)
            frameJson = frame.to_json(orient="records")
            frameJson = loads(frameJson.replace("NaN,", "null,"))
            if timeTrials:
                endTime = datetime.now()
                print("Total Time: " + str(endTime-startTime))
            return {
                "status": True,
                "message": message,
                "tablename": tablename,
                "ratingname": ratingName,
                "ratingcolumn": ratingColumn,
                "pctcolumn": pctColumn,
                "layerkinds": layerKinds,
                "inputcellsize": inputCellSizeValue,
                "mapsdirectory": mapsDirectory,
                "databasepath": databasePath,
                "frame": frameJson
            }
        except RatingCancelledError:
            tlogger.info("Rating was cancelled before any table was written.")
            return {"status": False, "cancelled": True, "message": "Rating cancelled", "errormessage": "The rating was cancelled."}
        except RatingUnavailableError as ex:
            # Expected outcome: report the reason itself to the user, without the logging wrapper.
            tlogger.warning(str(ex))
            return {"status": False, "message": str(ex), "errormessage": str(ex)}
        except Exception as ex:
            raise Exception("Unable to perform aggregation: " + str(ex))

    def fetchData(databaseLocation: str, aggregationRules: dict, aggregationParameters: dict) -> pd.DataFrame:
        """Method based out of SDV to build out a query to perform aggregation logic. Place the query results into a pandas dataframe"""

        primarywhere = ""
        unionquery = ""
        attributetable = aggregationRules["attributetablename"]
        attributecolumn = aggregationRules["attributecolumnname"]
        ruletype = aggregationRules["attributetype"]
        ruledesign = aggregationRules["ruledesign"]
        tiebreakdomain = aggregationRules["tiebreakdomainname"]
        componentlevel = aggregationRules["complevelattribflag"]
        attributetype = aggregationRules["attributelogicaldatatype"]
        sqlwhereclause = aggregationRules["sqlwhereclause"]
        nasisrulename = aggregationRules["nasisrulename"]
        primarycolumn = aggregationRules["primaryconcolname"]
        primarytype = aggregationRules["pcclogicaldatatype"]
        secondarycolumn = aggregationRules["secondaryconcolname"]
        secondarytype = aggregationRules["scclogicaldatatype"]
        compmonthlevel = aggregationRules["cmonthlevelattribflag"]
        horizonlevel = aggregationRules["horzlevelattribflag"]

        #Convert in to cm
        if aggregationParameters['depthuom'] == 'in':
            aggregationParameters['inchtop'] = aggregationParameters['depthtop']
            aggregationParameters['inchbot'] = aggregationParameters['depthbot']
            aggregationParameters['depthbot'] = round(aggregationParameters['depthbot'] * 2.54)
            aggregationParameters['depthtop'] = round(aggregationParameters['depthtop'] * 2.54)

        (status, conn, errorMessage) = DlUtilities.create_connection(databaseLocation)
        if not status:
            if errorMessage[-9::] == "not found":
                raise FileNotFoundError(errorMessage)
            return {"status": status, "message": f"Unable to connect to database {databaseLocation}"}
        rawRelationsQuery = f'''
            select ltabphyname, rtabphyname, ltabcolphyname, rtabcolphyname from mdstatrshipdet'''
        dbRelationsCursor = conn.cursor()
        dbRelationsCursor.execute(rawRelationsQuery)
        rshipdetailRows = dbRelationsCursor.fetchall()
        conn.close()
        rshipdetailcolumns = [d[0] for d in dbRelationsCursor.description]
        rshipdetailRecords = [dict(zip(rshipdetailcolumns, rshipdetailRow)) for rshipdetailRow in rshipdetailRows]
        (sqlRelations) = dataloader.getDBChildRelationsSQL(rshipdetailRecords, dict(), "mapunit", "", "", "", "")

        at = sqlRelations[attributetable]

        if not disableMukeyWhereClause:
            getmulistquery = "SELECT mukey FROM mapunit"
            (status, conn, errorMessage) = DlUtilities.create_connection(databaseLocation)
            db = conn.cursor()
            mulist = db.execute(getmulistquery).fetchall()
            conn.close()

        interpstable = "cointerp"
        mapunitkey = "mapunit.mukey"
        componentkey = "component.cokey"
        componentfkey = "cokey"
        choicecolumn = "choice"
        muSelect = 'select legend.areasymbol, legend.areaname, sacatalog.saversion, sacatalog.saverest, mapunit.mukey, mapunit.musym, null as nationalmusym, mapunit.muname, '
        #Removed as SYSTEM Tables are not in the template databases
        #muSelect +=	'(select museq from [SYSTEM - Mapunit Sort Specifications] mss where mss.lkey=legend.lkey and mss.mukey=mapunit.mukey) as museq, '
        muFrom = " from sacatalog, legend, mapunit"
        muWhere = " where sacatalog.areasymbol=legend.areasymbol and mapunit.lkey=legend.lkey"

        if attributetable == "cointerp":
            attributetable = interpstable

        attrFrom = None
        attrWhere = None
        fromnode = at['From']
        wherenode = at['Where']
        if fromnode is not None and wherenode is not None:
            attrFrom = str(fromnode)
            attrWhere = str(wherenode)
        else:
            raise AttributeError("Unrecognized attribute table: " + attributetable)

        #--------------------------------------------------------------------------------------------------------
        # Select clause additions for attribute, constraints and tiebreakers
        #--------------------------------------------------------------------------------------------------------

        if attributetype == "vtext":
            attribute = "substr(" + attributetable + "." + attributecolumn + ", 1, 255)"
        elif ruletype == "interpretation" and aggregationParameters["aggregationmethod"] == "weighted average":
            attribute = interpstable + ".interphr"
        else:
            attribute = attributetable + "." + attributecolumn

        nullconstraints = ", null as primaryconstraint, null as secondaryconstraint"
        if primarycolumn is not None:
            constraints = ", " + attributetable + "." + primarycolumn + " as primaryconstraint"
            constraints += ", " + ( attributetable + "." + secondarycolumn if secondarycolumn is not None else "null") + " as secondaryconstraint"
        else:
            constraints = nullconstraints

        #Not sure what tiebreaktype is used for. Even in SDV, intellisense is showing it as unused.
        if ruletype == "interpretation" and (ruledesign == 1 or ruledesign == 2):
            tiebreak = interpstable + ".interphr"
            tiebreaktype = "float"

        elif tiebreakdomain is not None:
            tiebreak = "(select choicesequence from mdstatdomdet where domainname = '" + tiebreakdomain + "' and " + choicecolumn + " = " + attributetable + "." + attributecolumn + ")"
            tiebreaktype = "integer"
        else:
            tiebreak = attribute
            tiebreaktype = attributetype

        select = muSelect + attribute + " as attributevalue, " + tiebreak + " as tiebreakvalue" + constraints
        if componentlevel:
            select += ", " + componentkey + " as cokey, component.compname, component.comppct_r"
            if ruletype == "interpretation" and (ruledesign == 1 or ruledesign == 2):
                select += ", " + interpstable + ".interphr"
            if attributetable == "chorizon" and (attributetype == "integer" or attributetype == "float"):
                select += ", chorizon.hzdept_r, chorizon.hzdepb_r"
                if aggregationParameters["layers"] == "all layers":
                    select += ", (select min(hzdept_r) from chorizon where chorizon." + componentfkey + " = " + componentkey
                    select += " and " + attributetable + "." + attributecolumn + " is not null and hzdept_r is not null and hzdepb_r is not null) as actualdepthtop"

                    select += ", (select max(hzdepb_r) from chorizon where chorizon." + componentfkey + " = " + componentkey
                    select += " and " + attributetable + "." + attributecolumn + " is not null and hzdept_r is not null and hzdepb_r is not null) as actualdepthbot"

                elif aggregationParameters["layers"] == "depth range":
                    select += ", (select min(hzdept_r) from chorizon where chorizon." + componentfkey + " = " + componentkey
                    select += " and " + attributetable + "." + attributecolumn + " is not null and hzdept_r is not null and hzdepb_r is not null and hzdept_r < "
                    select += str(aggregationParameters["depthbot"]) + " and hzdepb_r > " + str(aggregationParameters["depthtop"]) + ") as actualdepthtop"

                    select += ", (select max(hzdepb_r) from chorizon where chorizon." + componentfkey + " = " + componentkey
                    select += " and " + attributetable + "." + attributecolumn + " is not null and hzdept_r is not null and hzdepb_r is not null and hzdept_r < "
                    select += str(aggregationParameters["depthbot"]) + " and hzdepb_r > " + str(aggregationParameters["depthtop"]) + ") as actualdepthbot"
                else: #aggregationParameters.Layers == "surface layer"
                    select += ", (select min(hzdept_r) from chorizon where chorizon." + componentfkey + " = " + componentkey + " and "
                    select += attributetable + "." + attributecolumn + " is not null and hzdept_r = 0 and hzdepb_r is not null) as actualdepthtop"

                    select += ", (select max(hzdepb_r) from chorizon where chorizon." + componentfkey + " = " + componentkey + " and "
                    select += attributetable + "." + attributecolumn + " is not null and hzdept_r = 0 and hzdepb_r is not null) as actualdepthbot"

        #--------------------------------------------------------------------------------------------------------
        # Where clause additional conditions
        #--------------------------------------------------------------------------------------------------------

        where = muWhere + ("" if attrWhere is None or attrWhere == "" else " and " + attrWhere )
        if not disableMukeyWhereClause:
            if len(mulist) > 0:
                where += " and " + mapunitkey + " in (" + getmulistquery + ")"
        if (sqlwhereclause is not None and sqlwhereclause != ""):
            #Currently there is a discrepancy in the casing between what is coming in from upstream and what is stored in the database
            #To resolve this in the interim, we are going to have every compare done in lowercase.
            sqlwhereclause = str(sqlwhereclause)
            sqlwhereclause = "lower(" + sqlwhereclause
            if sqlwhereclause.__contains__("="):
                sqlwhereclause = sqlwhereclause.replace("='", ")=lower('").replace("= '", ")=lower('")
                sqlwhereclause = sqlwhereclause.replace(" or ", " or lower(").replace("lower((", "(lower(")
                sqlwhereclause = sqlwhereclause.replace("'", "')").replace("lower(')", "lower('")
            elif sqlwhereclause.__contains__(" in "):
                sqlwhereclause = sqlwhereclause.replace(" in ", ") in (")
                sqlwhereclause = sqlwhereclause.replace("('", "lower('").replace(", '", ", lower('")
                sqlwhereclause = sqlwhereclause.replace("'", "')").replace("lower(')", "lower('")
            else:
                raise ValueError("sqlwhereclause contains unexpected string: " + sqlwhereclause)
            where += " and " + sqlwhereclause
        if (nasisrulename is not None and nasisrulename != ""):
            where += " and " + interpstable + ".mrulename = '" + nasisrulename + "' and " + interpstable + ".ruledepth = 0"
        if (primarycolumn is not None and primarycolumn != ""):
            where += " and ("
            qp = "" if (primarytype == "integer" or primarytype == "float") else "'"
            qs = "" if (secondarytype == "integer" or secondarytype == "float") else "'"

            #Convert contraints into a list if not already and not None.
            if type(aggregationParameters["primaryconstraint"]) == str and (type(aggregationParameters["primaryconstraint"]) is not None or aggregationParameters["primaryconstraint"] != ""):
                aggrParam = [aggregationParameters["primaryconstraint"]]
            if type(aggregationParameters["secondaryconstraint"]) == str and (type(aggregationParameters["secondaryconstraint"]) is not None or aggregationParameters["secondaryconstraint"] != ""):
                secAggrParam = [aggregationParameters["secondaryconstraint"]]
            for idx, primeConstraint in enumerate(aggrParam):
                if idx > 0:
                    where += " or "
                primarywhere = attributetable + "." + primarycolumn + "=" + qp + primeConstraint + qp
                if (secondarycolumn is not None and secondarycolumn != ""):
                    where += "(" + primarywhere + " and " + attributetable + "." + secondarycolumn + "="
                    where += qs + secAggrParam[idx] + qs + ")"
                else:
                    where += primarywhere
            where += ")"
        if componentlevel and not fetchAllComps(aggregationParameters):
            where += " and component.comppct_r is not null and component.comppct_r > 0"
            if aggregationParameters["componentpercentagecutoff"] is not None:
                where += " and component.comppct_r >= " + str(aggregationParameters["componentpercentagecutoff"])
        if compmonthlevel:
            mb = monthSequence(aggregationParameters["monthbeg"])
            me = monthSequence(aggregationParameters["monthend"])
            monthcolumn =  "comonth.monthseq"
            if mb == me:
                where += " and " + monthcolumn + " = " + str(mb)
            elif mb < me:
                where += " and " + monthcolumn + " >= " + str(mb) + " and " + monthcolumn + " <= " + str(me)
            elif mb > me:
                where += " and (" + monthcolumn + " >= " + str(mb) + " or " + monthcolumn + " <= " + str(me) + ")"
        if horizonlevel:
            if aggregationParameters["layers"] == "surface layer":
                where += " and chorizon.hzdept_r = 0"
            elif aggregationParameters["layers"] == "depth range":
                where += " and chorizon.hzdept_r < " + str(aggregationParameters["depthbot"]) + " and hzdepb_r > " + str(aggregationParameters["depthtop"])
            if (attributetable == "chorizon" and (attributetype == "integer" or attributetype == "float") and aggregationParameters["layers"] != "surface layer"):
                where += " and " + attributetable + "." + attributecolumn + " is not null and chorizon.hzdept_r is not null and chorizon.hzdepb_r is not null"

        #--------------------------------------------------------------------------------------------------------
        # Put it all together.
        #--------------------------------------------------------------------------------------------------------

        query = select + muFrom + ("" if len(attrFrom) == 0 else ", " + attrFrom) + where

        #--------------------------------------------------------------------------------------------------------
        # Add back any missing components that may be needed in the aggregation.
        #--------------------------------------------------------------------------------------------------------

        if componentlevel and (aggregationParameters["interpretnullsaszero"]
                                    or aggregationParameters["aggregationmethod"] == "dominant component"
                                    or aggregationParameters["aggregationmethod"] == "dominant condition"):
            union = " union " + muSelect + "null as attributevalue, null as tiebreakvalue" + nullconstraints + ", " + componentkey + ", component.compname, component.comppct_r"
            if ruletype == "interpretation" and (ruledesign == 1 or ruledesign == 2):
                union += ", null as interphr"
            if attributetable == "chorizon" and (attributetype == "integer" or attributetype == "float"):
                union += ", null as hzdept_r, null as hzdepb_r, null as actualdepthtop, null as actualdepthbot"
            union += muFrom + ", component" + muWhere + " and component.mukey=mapunit.mukey"
            if not disableMukeyWhereClause:
                if len(mulist) > 0:
                    union += " and " + mapunitkey + " in (" + getmulistquery + ")"
            if not fetchAllComps(aggregationParameters):
                union += " and component.comppct_r is not null and component.comppct_r > 0"
                if aggregationParameters["componentpercentagecutoff"] is not None:
                    union += " and component.comppct_r >= " + str(aggregationParameters["componentpercentagecutoff"])
            union += " and " + componentkey   + " not in (select " + componentkey + muFrom
            union += ("" if len(attrFrom) == 0 else ", " + attrFrom) + where + ")"

            union += " and " + mapunitkey + " in (select " + mapunitkey + muFrom + ", " + attrFrom + where + ")"
            unionquery += union

        #--------------------------------------------------------------------------------------------------------
        # Add back any missing mapunits.
        #--------------------------------------------------------------------------------------------------------

        union = " union " + muSelect + "null as attributevalue, null as tiebreakvalue" + nullconstraints
        if componentlevel:
            union += ", null as cokey, null as compname, null as comppct_r"
            if ruletype == "interpretation" and (ruledesign == 1 or ruledesign == 2):
                union += ", null as interphr"
            if attributetable == "chorizon" and (attributetype == "integer" or attributetype == "float"):
                union += ", null as hzdept_r, null as hzdepb_r, null as actualdepthtop, null as actualdepthbot"
            union += muFrom
            union += muWhere
            if not disableMukeyWhereClause:
                if len(mulist) > 0:
                    union += " and " + mapunitkey + " in (" + getmulistquery + ")"
            union += " and " + mapunitkey + " not in (select "
            union += mapunitkey  + muFrom  + ("" if attrFrom == "" or attrFrom is None else ", " + attrFrom)
            union += where + ")"
            unionquery += union

        #--------------------------------------------------------------------------------------------------------
        # Order By clause.
            # Note: In SDV the order by clause uses a table called SYSTEM - Mapunit Sort Specifications. This is
            # logic that creates a custom sort order. For now we use ORDER BY areasymbol, musym.
            # Down the road we will want to include logic to mimic the museq from the SYSTEM - Mapunit Sort Specifications
        #--------------------------------------------------------------------------------------------------------

        unionquery += " order by legend.areasymbol, mapunit.musym" #, museq"

        (status, conn, errorMessage) = DlUtilities.create_connection(databaseLocation)
        if not status:
            return {"status": status, "message": f"Unable to connect to database {databaseLocation}"}

        conn.row_factory = sqlite3.Row
        db = conn.cursor()
        frame = pd.read_sql_query(query + unionquery, conn)
        conn.close()
        frame["rating"] = pd.Series(dtype=str)
        frame["pctofmapunit"] = pd.Series(dtype=int) #Attempting to set the pctofmapunit column to an int does not work. It's still set as a float64. Will address this in a future story
        return frame

    def initiallyAggregateData(frame: pd.DataFrame, aggregationRules: dict, aggregationParameters: dict) -> pd.DataFrame:
        """
        Find out if horizon aggregation is needed and, if so, do it. For each row of data find the effective depth range to aggregate within. Group
        rows that share the same mukey and cokey, mark all but the first item in each group for deletion later. Generate the totals for related fields
        for each group and add them to a new column. Using these new columns, perform aggregation.Afterwords delete all rows marked for deletion.
        """

        attributeTable = aggregationRules['attributetablename']
        attributeType = aggregationRules['attributelogicaldatatype']
        horizonaggregation = aggregationRules['horzaggmeth']

        if attributeTable == 'chorizon' and (attributeType == 'integer' or attributeType == 'float'):
            frame['id'] = frame.index
            depthTop = 0 if(aggregationParameters['depthtop'] is None) else int(aggregationParameters['depthtop'])
            depthBot = 0 if(aggregationParameters['depthbot'] is None) else int(aggregationParameters['depthbot'])

            #Select rows that need horizon aggregation. Modify this object, and then update frame with this data.
            horizonFrame = frame.loc[frame['actualdepthtop'].notnull() & frame['attributevalue'].notnull() & frame['hzdept_r'].notnull() & frame['hzdepb_r'].notnull()].copy()

            horizonFrame['thickness'] = pd.Series(dtype='float32')
            if aggregationParameters['layers'] == 'all layers' or depthBot == 0:
                horizonFrame['thickness'] = horizonFrame['hzdepb_r'] - horizonFrame['hzdept_r']
            else:
                horizonFrame.loc[horizonFrame['hzdepb_r'] > depthBot, 'hzdepb_r'] = depthBot
                horizonFrame.loc[horizonFrame['hzdept_r'] < depthTop, 'hzdept_r'] = depthTop
                horizonFrame['thickness'] = horizonFrame['hzdepb_r'] - horizonFrame['hzdept_r']
            horizonFrame.loc[horizonFrame['thickness'] < 0, 'thickness'] = 0


            horizonFrame['hzum'] = horizonFrame['thickness'].mul(horizonFrame['attributevalue'])
            horizonFrame[['thickness', 'attributevalue', 'tiebreakvalue', 'hzum']] = horizonFrame.groupby(['mukey', 'cokey'])[['thickness', 'attributevalue', 'tiebreakvalue', 'hzum']].transform('sum')

            #Calculate attribute and tiebreakvalue
            if horizonaggregation == 'weighted average':
                frame.loc[horizonFrame[horizonFrame['thickness'] > 0]['id'], ['attributevalue', 'tiebreakvalue']] =  horizonFrame['hzum'].div(horizonFrame['thickness'])
            else: #This is used for weighted sum. A small subset of ratings use this logic.
                frame.loc[horizonFrame[horizonFrame['thickness'] > 0]['id'], ['attributevalue', 'tiebreakvalue']] =  horizonFrame['hzum']
            frame.loc[horizonFrame[horizonFrame['thickness'] <= 0]['id'], ['attributevalue']] = pd.NA

            #Pandas can sometimes add extra decimal points that mess with aggregation logic later on. This is to prevent those scenarios from happening.
            #As of 10/30/2024, 4 is the max attributeprecision that is found in the sdm sdvattribute table.
                #Should this value increase, so should the rounding point. This may be a future enhancement.
            frame[['attributevalue', 'tiebreakvalue']] = frame[['attributevalue', 'tiebreakvalue']].round(4)

            #Drop duplicated rows and unneeded columns
            frame.drop_duplicates(subset=(['mukey', 'cokey']), keep='first', inplace=True)
            frame.drop(['hzdept_r', 'hzdepb_r', 'actualdepthtop', 'actualdepthbot'], axis='columns', inplace=True)
        return frame

    def reduceMultiples(frame: pd.DataFrame, aggregationRules: dict, aggregationParameters: dict) -> pd.DataFrame:
        """
        This private method reduces multiple values in the data prior to aggregating.  It reduces to a single row
        per mapunit or component depending on the level of the attribute being aggregated.  It keeps the row with
        the highest/lowest non-null tiebreak value for each mapunit/component depending upon what the tiebreak
        rule is for the attribute being aggregated.  If all tiebreak values for a mapunit/component are null, it
        keeps any one row for that mapunit/component.
        """

        frame.reset_index(inplace=True)
        frame['id'] = frame.index
        cl = aggregationRules['complevelattribflag'] == True
        subsetKeys = ['mukey', 'cokey'] if cl else ['mukey']
        #Ideally we would not need to create these two variables and just use the pandas inplace parameter
        #However, this does not seem to be updating the frame and as a result causing issues with the data.
        if cl:
            #In cases where we need to compare against mukey and cokey, set the index to those values to allow proper comparison against tiebreakNotNull
            #and tiebreakNull. This allows us to exlude records in frame that contain null tiebreakvalues for components that contain a value matching on mukey & cokey.
            frame.set_index(keys = ['mukey', 'cokey'], inplace=True, drop=False)
            tiebreakNotNull = (frame.loc[frame['tiebreakvalue'].notna()].sort_values(by=['tiebreakvalue'], ascending=(False if aggregationParameters['tiebreakrule'] else True))
                .drop_duplicates(subset=subsetKeys, keep='first'))
            tiebreakNull = frame.loc[(frame['tiebreakvalue'].isna()) & (~frame.index.isin(tiebreakNotNull.index))].drop_duplicates(subset=subsetKeys, keep='first')
        else:
            #In situations where we are just comparing against mukey, we do not need to modify the index and can just make a straight comparison.
            tiebreakNotNull = (frame.loc[frame['tiebreakvalue'].notna()].sort_values(by=['tiebreakvalue'], ascending=(False if aggregationParameters['tiebreakrule'] else True))
                .drop_duplicates(subset=subsetKeys, keep='first'))
            tiebreakNull = frame.loc[(frame['tiebreakvalue'].isna()) & (~frame['mukey'].isin(tiebreakNotNull['mukey']))].drop_duplicates(subset=subsetKeys, keep='first')
        frame = pd.concat([tiebreakNotNull, tiebreakNull], axis=0, join='outer')
        #Reset the index back to id to prevent issues with logic down the line.
        frame.set_index(keys= ['id'], inplace=True, drop=False)
        return frame

    def convertNullsToZeros(frame: pd.DataFrame) -> pd.DataFrame:
        """
        This private method converts null attribute and tiebreak values to zero.  This routine is called if the
        InterpretNullsAsZero flag is set.  It converts all null attribute and tiebreak values to zero.  However,
        if all attribute values for a given mapunit are null, then this conversion is not performed on those
        attribute values (or their corresponding tiebreak values) because we want to interpret "all nulls" as
        "no data".
        """
        frame['attributevaluemax'] = frame.groupby(frame['mukey'])['attributevalue'].transform('max')
        frame.loc[frame['attributevaluemax'].notna() & frame['attributevalue'].isna(), ['attributevalue', 'tiebreakvalue']] = 0
        frame.drop(['attributevaluemax'], axis='columns', inplace=True)
        return frame

    def aggregateData(frame: pd.DataFrame, aggregationRules: dict, aggregationParameters: dict) -> pd.DataFrame:
        """This method performs the final aggregation (to the mapunit level)."""
        # --------------------------------------------------------------------------------------------------------
        #  If no aggregation is to be performed (there is just one record per mapunit in this one case), then set
        #  the final rating value for each mapunit to it's corresponding attribute value.
        # --------------------------------------------------------------------------------------------------------
        frame['id'] = frame.index
        dtM = frame #Data table mapunit
        aggMethod = aggregationParameters['aggregationmethod']
        if (aggMethod == 'no aggregation necessary'):
            frame['rating'] = frame['attributevalue']
            frame['pctofmapunit'] = 100

        #--------------------------------------------------------------------------------------------------------
        # If aggregation is to be performed, start by modifying our existing dataset to separate the mapunits and
        # components into two tables.  A new table, Components, is added from a copy of the existing Results
        # table.  Any fake components (null cokey) created to add back a mapunit with no components are deleted.
        # If percent composition is significant for the aggregation method, then all components with a null percent
        # composition are also deleted.  Then the existing Results table is modified to remove all but a single
        # record per mapunit.  Aggregation is then performed.  Finally, the columns that are no longer needed in
        # the Results table are deleted.
        # --------------------------------------------------------------------------------------------------------
        else:
            dtC = frame.copy() #consider renaming "comps"
            dtM.drop_duplicates(subset=['mukey'], keep='first', inplace=True)
            dtC.dropna(subset=(['cokey'] if fetchAllComps(aggregationParameters) else ['cokey', 'comppct_r']), how='all', inplace=True)

            #---------------------------------------------------------------------------------------------------
            # Percent present for the selected condition
            # For each mapunit the final rating value is the sum of the percent compositions of all components
            # that remain after applying the Where conditions and constraints.
            # The percent of mapunit column contains the same number.
            #---------------------------------------------------------------------------------------------------
            if aggMethod == "percent present":
                #select all the rows (by mukey) where attributevalue is not null
                frame[frame['attributevalue'].notna()].groupby('mukey')

                #calculate the sum of the comppct_r column by mukey, then populate the rating column
                frame['rating'] = dtC.groupby(['mukey'])['comppct_r'].transform('sum')

                #set the rating to 0 for all records that have a null rating, then set pctofmapunit to be the same value as the rating
                frame['rating'].fillna(0, inplace=True)
                frame['pctofmapunit'] = frame['rating']

            #---------------------------------------------------------------------------------------------------
            # Most/Least Limiting:
            # For each mapunit, set its final rating to the attribute value for its component with the highest
            # or lowest tiebreak value.  For the Most Limiting aggregation method, use the highest tiebreak if
            # the attribute is a limitation (ruledesign=1) and use the lowest tiebreak if the attribute is a
            # suitability (ruledesign=2).  Do the opposite for the Least Limiting aggregation method.
            # If some components are not rated (null attribute value) the result is also "not rated" unless
            # there is a component that has the most extreme attribute value (such as a limitation value of
            # 1.0 with a Most Limiting aggregation type or 0.0 with a Least Limiting aggregation type.
            #---------------------------------------------------------------------------------------------------
            elif aggMethod == "most limiting" or aggMethod == "least limiting":
                #set the index to be the mukey, then create a new column that holds the attribute values
                dtM.set_index('mukey', inplace=True, drop=False)
                dtC['tempAttributeValues'] = dtC['attributevalue'].fillna(dtC['tiebreakvalue'])
                if aggMethod == "most limiting":
                    sortOrder = False if aggregationRules['ruledesign'] == 1 else True
                else:
                    sortOrder = True if aggregationRules['ruledesign'] == 1 else False

                # When most limiting, we need to sort the data first by mukey, then by tiebreakvalue in Descending Order.
                # Data Rows with a higher tiebreakvalue get pushed to the top in Descending order, and nulls are placed at the end (last)
                if (aggMethod == "most limiting"):
                    dtC.sort_values(by = ['mukey', 'tiebreakvalue'], ascending=sortOrder, inplace=True, na_position='last')
                # When Least limiting, we need to sort the data first by mukey, then by tiebreakvalue in Ascending Order.
                # Data Rows with a lower tiebreakvalue get pushed to the top in Ascending order, and nulls are placed at the beginning (first)
                else:
                    dtC.sort_values(by = ['mukey', 'tiebreakvalue'], ascending=sortOrder, inplace=True, na_position='first')

                #After the data is sorted based on the most or least limiting factor, grab the first occurrence of a given record.
                dtM['rating'] = dtC.groupby(['mukey']).first()['tempAttributeValues']

                # Set the pctofmapunit column
                dtMdtCMerge = pd.merge(dtM, dtC, left_on=dtM['mukey'], right_on=dtC['mukey'], suffixes= ('_x', r'_y'), how ='inner') #This could potentially be included in line 514
                dtM['pctofmapunit'] = dtMdtCMerge[(dtMdtCMerge['attributevalue_y'] == dtMdtCMerge['rating_x']) | (dtMdtCMerge["attributevalue_y"].isna() & dtMdtCMerge['rating_x'].isna())].groupby('mukey_x')['comppct_r_y'].sum()
            #---------------------------------------------------------------------------------------------------
            # Weighted Average:
            # For each mapunit, set its final rating value to the weighted average of all of its components'
            # attribute values.  If the components for the mapunit all have null attribute values, leave the
            # rating null.
            #---------------------------------------------------------------------------------------------------
            elif aggMethod == "weighted average":
                #NOTE: Most of the data matched for weighted average, but found some cases where the rating and pctofmapunit are incorrect.
                #Set the totalcomppct to the sum of the comppct_r for all mukeys
                #If the entire frame is null for attribute value, do not perform any aggregation and hit the raise warning block before trying to return the frame.
                if not dtC['attributevalue'].isna().all():
                    dtC['totalcomppct'] = pd.Series(dtype='int')
                    dtC['totalcomppct'] = dtC['totalcomppct'].fillna(dtC['mukey'].map(dtC[dtC['attributevalue'].notna()].groupby('mukey')['comppct_r'].sum().astype(int)))
                    dtC['totalcomppct'] = dtC.loc[dtC['totalcomppct'].notna(), 'totalcomppct'].astype('int')

                    # Define and assign values for the doubleattribute & weightedattribute columns
                    dtC['doubleattribute'] = pd.Series(dtype=float)
                    dtC['doubleattribute'] = dtC['attributevalue']
                    dtC['weightedattribute'] = pd.Series(dtype=float)
                    dtC['weightedattribute'] = (dtC['doubleattribute'].mul(dtC['comppct_r'])).div(dtC['totalcomppct'])

                    #Set the rating to the sum of the weightedattribute for all mukeys
                    dtM['rating'] = dtC.groupby(['mukey'])['weightedattribute'].transform('sum').where(dtC['attributevalue'].notna())
                    #Set the pctofmapunit to the sum of the comppct_r for all mukeys
                    dtM['pctofmapunit'] = dtC['totalcomppct']

                    # Drop columns at the end
                    dtC.drop(['doubleattribute', 'weightedattribute', 'totalcomppct'], axis='columns', inplace=True)

            #---------------------------------------------------------------------------------------------------
            # Minimum or Maximum:
            # For each mapunit, set its final rating to the attribute value for its component with the highest
            # or lowest tiebreak value (depending upon the tiebreak rule parameter) with non-null tiebreak
            # values taking precedence.
            #---------------------------------------------------------------------------------------------------
            elif aggMethod == "minimum or maximum":
                sortAssending = False if aggregationParameters['tiebreakrule'] else True
                drs = dtC.where((dtC['tiebreakvalue'].notna() & dtC['mukey'].isin(dtM['mukey'])) | (dtC['tiebreakvalue'].isna()
                                & dtC['mukey'].isin(dtM['mukey']))).sort_values(by = ['tiebreakvalue'], ascending=sortAssending)

                # Set the rating column to the first occurance of the attributevalue
                dtM['rating'] = dtM['mukey'].map(drs.groupby('mukey')['attributevalue'].first().to_dict())
                dtMdtCMerge = pd.merge(dtM, dtC, on='mukey', suffixes= ('_x', r'_y'), how ='inner') #This could potentially be included in line 514

                #TODO: Potentially round the value of dtMdtCMerge for attributevalue in order to grab rounded values. I.E if a component has a 8.5 rating
                # with pctofmapunit of 40 and another component has a rating of 8.6 with pctofmapunit of 45, and we round the rating to a whole number,
                # the pctofmapunit for the final rating should be 85%. Currently the value is being set to either 40 or 45 depending on the tiebreak
                # rule due to rounding taking place in finishForDisplay.

                # Set the pctofmapunit column
                dtM.set_index('mukey', inplace=True, drop=False)
                dtM['pctofmapunit'] = dtMdtCMerge[(dtMdtCMerge['attributevalue_y'] == dtMdtCMerge['rating_x']) | (dtMdtCMerge["attributevalue_y"].isna()
                                                & dtMdtCMerge['rating_x'].isna())].groupby('mukey')['comppct_r_y'].sum()
                #print(dtM)

            #---------------------------------------------------------------------------------------------------
            # Dominant Component:
            # For each mapunit, set its final rating to the attribute value for its component with the highest
            # percent composition.  If more than one component shares the high percent composition, use the
            # highest or lowest non-null tiebreak value (depending upon the tiebreak rule parameter) as a tie
            # breaker.  Note that there will always be at least one non-null tiebreak value.
            #---------------------------------------------------------------------------------------------------
            elif aggMethod == "dominant component":
                dtC['aggc'] = dtC.groupby('mukey')['comppct_r'].transform('max')
                sortAssending = False if aggregationParameters['tiebreakrule'] else True
                drs = dtC.where((dtC['tiebreakvalue'].notna() & (dtC['comppct_r'] == dtC['aggc'])
                                & dtC['mukey'].isin(dtM['mukey'])) | ((dtC['comppct_r'] == dtC['aggc'])
                                & dtC['mukey'].isin(dtM['mukey']))).sort_values(by = ['tiebreakvalue'], ascending=sortAssending).groupby('mukey').first()

                if len(drs) == 0:
                    drs = dtC['mukey'].where(dtC['comppct_r'] == dtC['aggc'])

                dtM.set_index('mukey', inplace=True, drop=False)

                #If component % cutoff does not filter out all records or other niche scenarios.
                if len(drs) > 0:
                    dtM['rating'] = drs['attributevalue'] #Rating is getting set as Python 'None' rather than Null
                    dtM['pctofmapunit'] = drs['comppct_r']

            #---------------------------------------------------------------------------------------------------
            #Dominant Condition:
            #For each mapunit, set its final rating to the attribute value associated with the condition that
            #has the highest total percent composition from among all components associated with that mapunit.
            #A condition is defined using the attribute value and primary and secondary constraint values.
            #If more than one condition shares the high total percent composition, use the condition with the
            #highest or lowest tiebreak value (depending upon the tiebreak rule parameter) with non-null
            #tiebreak values taking precedence.
            #Attribute values are grouped by temporarily adding a copy of the Component DataTable (Groups) to
            #the original DataSet with a child relationship to the Component DataTable.  Rows within the parent
            #Component table are deleted until only rows with unique attribute value/primary constraint/
            #secondary constraint triplets remain for each mapunit.  Two new expression columns are then added
            #to this table to calculate the sum of the percent compositions and the highest or lowest tiebreak
            #value for each set of child records for each parent row.  Once the setup is done, the mapunits are
            #traversed and for each, the component records with the maximum total percent composition are
            #returned and sorted appropriately by their highest or lowest tiebreak values.
            #--------------------------------------------------------------------------------------------------
            elif aggMethod == "dominant condition":
                dtG = dtC.copy() #dtG stands for data table Groups
                dtM.set_index('mukey', inplace=True, drop=False) #Set index to mukey to ease setting the values in this method
                #Get the minmax from dtG group based on user parameters
                dtC['dc_minmaxtiebreak'] = (dtG.groupby(['mukey', 'attributevalue', 'primaryconstraint', 'secondaryconstraint'], dropna=False, as_index=False)['tiebreakvalue']
                        .transform("max" if aggregationParameters['tiebreakrule'] else "min"))
                #Get the comppct_r for dtG group
                dtC['dc_totalcomppct'] = dtG.groupby(['mukey', 'attributevalue', 'primaryconstraint', 'secondaryconstraint'], dropna=False, as_index=False)['comppct_r'].transform("sum")
                #Get the max of dc_totalcomppct for dtC group
                dtC['aggc'] = dtC.groupby(['mukey'])['dc_totalcomppct'].transform("max")
                #Create an subset dataframe where aggc matches dc_totalcomppct OR aggc is null, sort order by user parameter, grabbing record containing the smallest or largest value
                filteredDtM = (dtC.where((dtC['aggc'] == dtC['dc_totalcomppct']) | dtC['aggc'].isna())
                        .sort_values(['dc_minmaxtiebreak'], ascending= False if aggregationParameters['tiebreakrule'] else True).groupby('mukey').first())
                #if dtM is in dtG: set rating equal to the first rows attribute in dtC since we have sorted values.
                dtM['rating'] = filteredDtM.loc[(filteredDtM.index.isin(dtM['mukey'])) & (filteredDtM['aggc'] == filteredDtM['dc_totalcomppct']), ['attributevalue']]
                #Merge dtG and dtM to ease finding the necessary datapoints to place back into dtM
                mergeDT = dtG.merge(dtM[['mukey', 'rating']], how="left", left_on=dtG['mukey'], right_on=dtM['mukey'], suffixes=('_dtG', '_dtM'))
                #Where (dtG.attributevalue matches dtM.rating OR (dtG.attributevalue is null AND dtM.rating is null)) AND mukeys match, set index to mukey to allow the
                #setting to find the necessary row, group on mukey and get the sum of dtG.comppct_r
                dtM['pctofmapunit'] = (mergeDT.loc[((mergeDT['attributevalue'] == mergeDT['rating_dtM']) | (mergeDT['attributevalue'].isna() & mergeDT['rating_dtM'].isna()))
                        & (mergeDT['mukey_dtG'] == mergeDT['mukey_dtM'])].set_index('mukey_dtG').groupby('mukey_dtG')[['comppct_r']].sum())

            #---------------------------------------------------------------------------------------------------
            # Throw an exception if an invalid aggregation method was specified.
            #---------------------------------------------------------------------------------------------------
            else:
                raise Exception("Invalid aggregation method specified")

        #-----------------------------------------------------------------------------------------------------
        # Remove all of the columns at the component level that are no longer needed in the Results table.
        #-----------------------------------------------------------------------------------------------------
            dtM.drop(['cokey', 'compname', 'comppct_r'], axis='columns', inplace=True)
            if (aggregationRules['attributetype'] == 'interpretation' and aggregationRules['ruledesign'] == 1 or aggregationRules['ruledesign'] == 2):
                dtM.drop(['interphr'], axis='columns', inplace=True)

        # --------------------------------------------------------------------------------------------------------
        # Finally, remove all of the columns that are no longer needed in the Results table and return.
        # --------------------------------------------------------------------------------------------------------

        frame.drop(['attributevalue', 'tiebreakvalue', 'primaryconstraint', 'secondaryconstraint'], axis='columns', inplace=True)
        #For testing
        frame.drop(['id', 'index'], axis='columns', inplace=True)

        #If the entire rating column is null, there is either no data for the particular rating or a severe problem occured.
        if frame['rating'].isna().all():
            raise Warning("Cannot find related data for this database. This is typically because no underlying rating data is available for the selected database.")
        return frame

    def finishForDisplay(frame: pd.DataFrame, aggregationRules: dict, aggregationParameters: dict, databaseLocation: str):
        """
        This private method cleans up the results that are to be returned.  First, if all mapunit ratings are
        null, it returns null since no ratings were calculated for any of the mapunits that were passed in.
        The Components table used in aggregation is removed.  If a non-class soil interpretation was aggregated,
        then a new Components and Reasons tables are added.  These two tables contain additional information for
        reporting purposes about how a mapunit rating was arrived at.
        """

        interpstable = 'cointerp'
        mapunitkey = 'mapunit.mukey'
        componentkey = 'component.cokey'
        interpsfkey = 'cokey'
        fromstatement = ' from mapunit, component, cointerp'
        where = ' where mapunit.mukey=component.mukey and component.cokey=cointerp.cokey'

        reasons = None
        #If the attribute that was aggregated is a soil interpretation, create and fill a new Components table.
        if aggregationRules['attributetype'] == 'interpretation':
        #Start by generating and running a query to retrieve all components back for the mapunits.  Select
        #the interphrc column temporarily to be used in cleaning up the records that aren't really desired
        #and the localphase column temporarily to modify the compnames on all remaining records.

            query = f"select {mapunitkey} as mukey, {componentkey} as cokey, component.compname, component.comppct_r, interphr, interphrc, component.localphase"
            query += fromstatement
            query += where
            if not disableMukeyWhereClause:
                query += f" and {mapunitkey} in (select mukey from mapunit)"

            if not fetchAllComps(aggregationParameters):
                query += ' and component.comppct_r is not null'
            if (aggregationParameters['componentpercentagecutoff'] is not None and aggregationParameters['componentpercentagecutoff'] != 0):
                query += f" and component.comppct_r >= {str(aggregationParameters['componentpercentagecutoff'])}"
            query += f" and mrulename = '{aggregationRules['nasisrulename']}' and ruledepth = 0"
            query += f" order by '{mapunitkey}', component.comppct_r desc"
            (status, conn, errorMessage) = DlUtilities.create_connection(databaseLocation)

            components = pd.read_sql_query(query, conn)
            conn.close()

            #Traverse the list of mapunits and delete all components that don't have the same interpretation
            #rating class as the final rating that was calculated for the associated mapunit.  Then traverse all
            #remaining components and alter their compnames using the localphase as needed.  Remove the two
            #temporary columns.

            mergedFrame = components.reset_index().merge(frame[['mukey', 'rating']], how="left", left_on=components['mukey'], right_on=frame['mukey'])
            #Drop rows where the interphrc is null or does not match rating
            components.drop(mergedFrame.loc[(mergedFrame['interphrc'].isna()) | (mergedFrame['interphrc'] != mergedFrame['rating'])].index, axis="index", inplace=True)
            #If we have a value for localphase append it to the compname
            components.loc[components['localphase'].notna(), 'compname'] += ', ' + components.loc[components['localphase'].notna(), 'localphase']

            #Create a list of cokeys
            cokeyList = "'"
            cokeyList += "', '".join(components['cokey'].astype(str).to_list())
            cokeyList += "'"

            #Build out reasons table. Note that this data may not match Soil Data Viewer, as the user must opt into including subrules when importing data
            if aggregationRules['ruledesign'] == 1 or aggregationRules['ruledesign'] == 2:
                query = f"select {interpsfkey} as cokey, interphrc, interphr from {interpstable} c where mrulename = '{aggregationRules['nasisrulename']}'"
                query += f' and ruledepth = 1 and {interpsfkey} in ("{cokeyList}") and exists (select * from {interpstable} where mrulename = c.mrulename and '
                query += f" {interpsfkey} = c.{interpsfkey} and ruledepth = 0 and interphr is not null) order by seqnum"
                (status, conn, errorMessage) = DlUtilities.create_connection(databaseLocation)
                reasons = pd.read_sql_query(query, conn)
                conn.close()
        isint = aggregationRules['effectivelogicaldatatype'] == 'integer'
        isWtaInterp = aggregationParameters['aggregationmethod'] == 'weighted average' and aggregationRules['attributetype'] == 'interpretation'
        #Determine where and if we need to round.
        if isint or isWtaInterp or aggregationRules['effectivelogicaldatatype'] == 'float':
            #Set how we are rounding using the python built in decimal library
            getcontext().rounding = ROUND_HALF_UP
            if isint: precision = 0
            elif isWtaInterp: precision = 3
            else: precision = int(aggregationRules['attributeprecision'])
            frame['rating'] = frame.loc[frame['rating'].notna()]['rating'].apply(lambda x: roundHalfUp(x, precision))
        frame['pctofmapunit'] = frame['pctofmapunit'].astype('Int8')
        #frame.to_json(".json", orient="records", indent=2)
        return frame, reasons

    def generateRatingTable(frame: pd.DataFrame, aggregationRules: dict, aggregationParameters: dict, databaseLocation: str, reasons: pd.DataFrame):
        """
        Rating table is created for each transaction when user tries to generate rating. Rating table starts
        with rating_ , append attribute name, primary constraint, secondary constraint, aggregation method,
        layer name and unit of measurement if applicable and exist for selected rating generation scenario.
        Replace the rating table if already exists.
        """
        (status, conn, errorMessage) = DlUtilities.create_connection(databaseLocation)
        if status:
            (status, isGeopackageTrue, errormessage) = dataloader.isGeopackage(databaseLocation)
        else:
            return errorMessage

        try:
            conn.execute('BEGIN TRANSACTION;')
            attrname=prconstr=secdconstr=aggrname=lyrname=deptuom=monthname=""
            cursor = conn.cursor()
            if 'attributename' in aggregationParameters:
                cursor.execute(f"SELECT resultcolumnname FROM sdvattribute WHERE lower(attributename) = '{aggregationParameters['attributename']}';")
                col_attrname = cursor.fetchall()
                attrname = col_attrname[0][0] + "_"

########################################################START STEPHENS AI EDIT#####################################
            cursor.execute(
                f"SELECT attributename, maplegendclasses, maplegendkey, maplegendxml, nullratingreplacementvalue FROM sdvattribute WHERE lower(attributename) = '{aggregationParameters['attributename']}';"
            )

            legendRow = cursor.fetchone()
            if legendRow is None:
                raise ValueError(
                    "Could not find SDV attribute metadata for "
                    f"{aggregationParameters['attributename']}."
                )
            attributeDisplayName = legendRow[0]
            mapLegendClasses = legendRow[1]
            mapLegendKey = legendRow[2]
            mapLegendXml = legendRow[3]
            nullRatingReplacementValue = legendRow[4]
            reportNullRatingReplacementValue = None
            aggregationDisplayName = {
                "dominant condition": "Dominant Condition",
                "dominant component": "Dominant Component",
                "weighted average": "Weighted Average",
                "most limiting": "Most Limiting",
                "least limiting": "Least Limiting",
                "minimum or maximum": "Min/Max",
                "percent present": "Percent Present",
                "no aggregation necessary": "No Aggregation"
            }.get(
                aggregationParameters["aggregationmethod"],
                aggregationParameters["aggregationmethod"].title()
            )
            # Build a descriptive name from the same selections used to
            # make the rating table and rating column unique.
            displayNameParts = [attributeDisplayName]

            primaryConstraint = aggregationParameters.get("primaryconstraint")
            secondaryConstraint = aggregationParameters.get("secondaryconstraint")
            for constraintValue in (primaryConstraint, secondaryConstraint):
                if constraintValue:
                    if isinstance(constraintValue, (list, tuple)):
                        constraintValue = ", ".join(
                            str(value) for value in constraintValue
                        )
                    displayNameParts.append(str(constraintValue))

            displayNameParts.append(aggregationDisplayName)

            layerOption = aggregationParameters.get("layers")
            if layerOption == "surface layer":
                displayNameParts.append("Surface Layer")
            elif layerOption == "all layers":
                displayNameParts.append("All Layers")
            elif layerOption == "depth range":
                depthUnit = aggregationParameters.get("depthuom") or "cm"
                if depthUnit == "in":
                    depthTop = aggregationParameters.get(
                        "inchtop", aggregationParameters.get("depthtop")
                    )
                    depthBottom = aggregationParameters.get(
                        "inchbot", aggregationParameters.get("depthbot")
                    )
                    depthUnitLabel = "in"
                else:
                    depthTop = aggregationParameters.get("depthtop")
                    depthBottom = aggregationParameters.get("depthbot")
                    depthUnitLabel = "cm"
                displayNameParts.append(
                    f"{depthTop}_{depthBottom}{depthUnitLabel}"
                )

            beginningMonth = aggregationParameters.get("monthbeg")
            endingMonth = aggregationParameters.get("monthend")
            if beginningMonth and endingMonth:
                beginningAbbrev = str(beginningMonth).title()[:3]
                endingAbbrev = str(endingMonth).title()[:3]
                if beginningAbbrev == endingAbbrev:
                    displayNameParts.append(beginningAbbrev)
                else:
                    displayNameParts.append(
                        f"{beginningAbbrev}_{endingAbbrev}"
                    )

            layerDisplayName = " - ".join(
                str(part).strip() for part in displayNameParts
                if part is not None and str(part).strip()
            )

            tlogger.info(
                f"mapLegendClasses={mapLegendClasses}, mapLegendKey={mapLegendKey}"
            )


######################################################## END STEPHENS AI EDIT######################################

            cursor.execute(f"SELECT algorithminitials FROM sdvalgorithm WHERE lower(algorithmname) = '{aggregationParameters['aggregationmethod']}';")
            col_aggrname = cursor.fetchall()

            prconstr = aggregationParameters['primaryconstraint'].replace("- ","_").replace(" ","_").replace("-","_").replace(",","").replace("(","").replace(")","").replace(".","") + "_" if aggregationParameters['primaryconstraint'] else ""
            secdconstr = aggregationParameters['secondaryconstraint'].replace("- ","_").replace(" ","_").replace("-","_").replace(",","").replace("(","").replace(")","").replace(".","") + "_" if aggregationParameters['secondaryconstraint'] else ""
            aggrname = col_aggrname[0][0]
            if aggregationParameters['layers'] == "surface layer":
                lyrname = "_" + "SL"
            elif aggregationParameters['layers'] == "all layers":
                lyrname = "_" + "AL"
            elif aggregationParameters['layers'] == "depth range":
                if aggregationParameters['depthuom'] == 'cm':
                    lyrname = "_" + str(aggregationParameters['depthtop']) + "_" + str(aggregationParameters['depthbot'])
                else:
                    lyrname = "_" + str(aggregationParameters['inchtop']) + "_" + str(aggregationParameters['inchbot'])
                deptuom = "_" + aggregationParameters['depthuom']
            if aggregationParameters["monthbeg"] is not None and aggregationParameters["monthend"]:
                monthname = "_" + aggregationParameters["monthbeg"][:3] + "_" + aggregationParameters["monthend"][:3]
            ratingcolname = attrname + prconstr + secdconstr + aggrname + lyrname + deptuom + monthname

            ratingtbname = "rating_" + ratingcolname    # + "_auto"
            pctMUcolname = "pctMU_" +  ratingcolname    #"pctofmapunit"
            #ratingcolname = 'rating'
            del_columns = ['saversion','saverest','nationalmusym']
            frame.drop(columns=del_columns, inplace=True, axis=1)

            # Match Web Soil Survey rating-table behavior. Some SDV
            # attributes define a real replacement for an otherwise NULL
            # final map-unit rating, such as 201 for the >200 depth class or
            # "None" for frequency classes. Apply the replacement to the
            # final aggregated rating before writing the rating table and
            # before creating ArcGIS Pro or QGIS map files.
            if nullRatingReplacementValue is not None:
                nullRatingMask = frame['rating'].isna()
                nullRatingCount = int(nullRatingMask.sum())
                if nullRatingCount > 0:
                    effectiveDataType = str(
                        aggregationRules.get(
                            'effectivelogicaldatatype',
                            aggregationRules.get(
                                'attributelogicaldatatype',
                                ''
                            )
                        )
                    ).strip().lower()

                    replacementValue = nullRatingReplacementValue
                    if effectiveDataType == 'integer':
                        replacementValue = int(
                            Decimal(str(nullRatingReplacementValue))
                        )
                    elif effectiveDataType in ('float', 'double', 'real'):
                        replacementValue = float(nullRatingReplacementValue)
                    elif effectiveDataType in ('choice', 'string', 'text'):
                        replacementValue = str(nullRatingReplacementValue)

                    frame.loc[nullRatingMask, 'rating'] = replacementValue
                    tlogger.info(
                        f"Replaced {nullRatingCount} NULL final ratings "
                        f"with {replacementValue!r} for "
                        f"{attributeDisplayName}. "
                        f"Report value="
                        f"{reportNullRatingReplacementValue!r}"
                    )

            frame.rename(columns={'rating':ratingcolname}, inplace=True)
            frame.rename(columns={'pctofmapunit':pctMUcolname}, inplace=True)

            cursor.execute(f"DROP TABLE IF EXISTS {ratingtbname};")
            ratingcolnmtype = frame[ratingcolname].dtype
            if pd.api.types.is_integer_dtype(ratingcolnmtype):
                ratingcolnmtype = 'INTEGER'
            elif pd.api.types.is_float_dtype(ratingcolnmtype):
                ratingcolnmtype = 'REAL'
            elif pd.api.types.is_string_dtype(ratingcolnmtype) or pd.api.types.is_object_dtype(ratingcolnmtype):
                ratingcolnmtype = 'TEXT'
            else:
                ratingcolnmtype = 'TEXT'

            pctMUcolnametype = frame[pctMUcolname].dtype
            if pd.api.types.is_integer_dtype(pctMUcolnametype):
                pctMUcolnametype = 'INTEGER'
            elif pd.api.types.is_float_dtype(pctMUcolnametype):
                pctMUcolnametype = 'REAL'
            elif pd.api.types.is_string_dtype(pctMUcolnametype) or pd.api.types.is_object_dtype(pctMUcolnametype):
                pctMUcolnametype = 'TEXT'
            else:
                pctMUcolnametype = 'TEXT'

            #cursor.execute(f"CREATE INDEX IF NOT EXISTS DI_{ratingtbname} ON {ratingtbname} (mukey);")
            cursor.execute(f"CREATE TABLE [{ratingtbname}] ([areasymbol] TEXT, [areaname] TEXT, [mukey] INTEGER, [musym] TEXT, [muname] TEXT, [{ratingcolname}] {ratingcolnmtype}, [{pctMUcolname}] {pctMUcolnametype}, CONSTRAINT PK_{ratingtbname} PRIMARY KEY (mukey) )")
            frame.to_sql(ratingtbname, conn, if_exists='append', index=False)

            if isGeopackageTrue:
                cursor.execute(f"SELECT table_name FROM gpkg_contents WHERE table_name = '{ratingtbname}'")
                IsRatingTbExist = cursor.fetchone()
                if IsRatingTbExist:
                    cursor.execute(f"DELETE FROM gpkg_contents WHERE table_name = '{ratingtbname}'")
                getMbrSql = "SELECT min_x, min_y, max_x, max_y FROM gpkg_contents WHERE table_name = 'sapolygon';"
                cursor.execute(getMbrSql)
                (min_x, min_y, max_x, max_y) = cursor.fetchall()[0]
                cursor.execute(f"INSERT INTO gpkg_contents(table_name, data_type, identifier, description, min_x, min_y, max_x, max_y, srs_id) VALUES('{ratingtbname}', 'attributes', '{ratingtbname}', '', {min_x}, {min_y}, {max_x}, {max_y}, 4326 );")
            conn.commit()
            layerKinds = []
            # One raster layer per map unit zone (CONUS, Alaska, Hawaii, Mexico, territories).
            # The vector layer covers the whole database, so it is written once, with the first zone.
            zones = findMurasters(databaseLocation) or [(None, "")]
            for zoneIndex, (zonePath, zoneLabel) in enumerate(zones):
                try:
                    createLayerFile(
                        databaseLocation,
                        ratingtbname,
                        ratingcolname,
                        pctMUcolname,
                        frame,
                        mapLegendClasses,
                        mapLegendKey,
                        mapLegendXml,
                        layerDisplayName,
                        createdLayers=layerKinds,
                        murasterPath=zonePath,
                        regionLabel=zoneLabel,
                        includeVector=(zoneIndex == 0)
                    )

                except Exception as ex:
                    tlogger.warning(
                        f"Layer file generation failed for {zoneLabel or 'CONUS'}: {str(ex)}"
                    )

                    tlogger.info(
                        f"mapLegendClasses={mapLegendClasses}, mapLegendKey={mapLegendKey}"
                    )

            #Changing column names back to standardize response
            frame.rename(columns={ratingcolname:'rating'}, inplace=True)
            frame.rename(columns={'pctMU_'+ratingcolname:'pctofmapunit'}, inplace=True)
            return {
                "tablename": ratingtbname,
                "ratingname": layerDisplayName,
                "ratingcolumn": ratingcolname,
                "pctcolumn": pctMUcolname,
                "layerkinds": layerKinds,
                "inputcellsize": inputCellSize(databaseLocation),
                "mapsdirectory": os.path.dirname(databaseLocation),
                "databasepath": databaseLocation
            }
        except sqlite3.Error as e:
            conn.rollback()
            raise sqlite3.Error(e)
        except Exception as e:
            conn.rollback()
            raise Exception(e)
        finally:
            conn.close()

def createLayerFile(
    databaseLocation,
    ratingtbname,
    ratingcolname,
    pctMUcolname,
    frame,
    mapLegendClasses,
    mapLegendKey,
    mapLegendXml,
    layerDisplayName,
    createdLayers=None,
    murasterPath=None,
    regionLabel="",
    includeVector=True
):
    """
    Create the ArcGIS Pro and QGIS layer files for a rating. Each kind of file
    that is written is appended to createdLayers as one of "arcgis-vector",
    "arcgis-raster", or "qgis-vector", so the caller knows what exists even if
    a later step fails.
    """
    if createdLayers is None:
        createdLayers = []
    import glob
    import json
    import os
    import re
    import zipfile

    mapsArcGISFolder = os.path.join(
        os.path.dirname(databaseLocation),
        "Maps ArcGIS"
    )
    vectorMapsFolder = os.path.join(
        mapsArcGISFolder,
        "Vector Maps"
    )
    rasterMapsFolder = os.path.join(
        mapsArcGISFolder,
        "Raster Maps"
    )
    mapsQgisFolder = os.path.join(
        os.path.dirname(databaseLocation),
        "Maps QGIS"
    )
    qgisVectorMapsFolder = os.path.join(
        mapsQgisFolder,
        "Vector Maps"
    )
    databaseFolder = os.path.dirname(databaseLocation)
    if murasterPath:
        murasterFiles = [murasterPath]
    else:
        murasterFiles = glob.glob(
            os.path.join(databaseFolder, "muraster*.tif")
        )

    tlogger.info(f"murasterFiles={murasterFiles}")

    hasRaster = len(murasterFiles) > 0
    murasterFileName = None
    if hasRaster:
        murasterFileName = os.path.basename(murasterFiles[0])

    (status, conn, errorMessage) = DlUtilities.create_connection(
        databaseLocation
    )
    if not status:
        raise Exception(errorMessage)

    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 1
            FROM main.mupolygon
            LIMIT 1
        """)
        hasVector = cursor.fetchone() is not None and includeVector
    finally:
        conn.close()

    if not hasRaster and not hasVector:
        tlogger.info(
            "No muraster TIFF and no mupolygon records found. "
            "Skipping layer creation."
        )
        return None

    os.makedirs(mapsArcGISFolder, exist_ok=True)
    if hasRaster:
        os.makedirs(rasterMapsFolder, exist_ok=True)
    if hasVector:
        os.makedirs(vectorMapsFolder, exist_ok=True)
        os.makedirs(qgisVectorMapsFolder, exist_ok=True)

    tlogger.info(f"hasRaster={hasRaster}")
    tlogger.info(f"hasVector={hasVector}")

    vectorLayerFilePath = None
    if hasVector:
        vectorLayerFilePath = createVectorLayerFile(
            databaseLocation,
            ratingtbname,
            ratingcolname,
            pctMUcolname,
            vectorMapsFolder,
            frame,
            mapLegendClasses,
            mapLegendKey,
            mapLegendXml,
            layerDisplayName
        )
        createdLayers.append("arcgis-vector")

        try:
            createQgisVectorLayerFile(
                databaseLocation,
                ratingtbname,
                ratingcolname,
                qgisVectorMapsFolder,
                frame,
                mapLegendClasses,
                mapLegendKey,
                mapLegendXml,
                layerDisplayName
            )
            createdLayers.append("qgis-vector")
        except Exception as ex:
            tlogger.warning(
                f"QGIS vector layer generation failed: {str(ex)}"
            )

    if not hasRaster:
        tlogger.info(
            "No muraster TIFF found. "
            "Skipping raster layer creation."
        )
        return vectorLayerFilePath

    legendKey = int(mapLegendKey)
    rasterTemplateLookup = {
        1: (
            "muraster_ArcGIS_Pro_"
            "Custom_Classes_Defined.txt"
        ),
        2: (
            "muraster_ArcGIS_Pro_"
            "Custom_Unique_Values_Defined.txt"
        ),
        3: (
            "muraster_ArcGIS_Pro_"
            "Natural_Break_Classes_"
            "Progressive_Spectrum_Full_Bright.txt"
        ),
        4: (
            "muraster_ArcGIS_Pro_"
            "Unique_Values_Random_Basic_Random.txt"
        ),
        5: (
            "muraster_ArcGIS_Pro_"
            "Stoplight_Interpretation_Defined.txt"
        ),
        6: (
            "muraster_ArcGIS_Pro_"
            "Custom_Classes_Progressive_"
            "Spectrum_Full_Bright.txt"
        ),
        7: (
            "muraster_ArcGIS_Pro_"
            "Custom_Unique_Values_Progressive_"
            "Spectrum_Full_Bright.txt"
        ),
        8: (
            "muraster_ArcGIS_Pro_"
            "Custom_Unique_Values_Random_"
            "Basic_Random.txt"
        )
    }
    if legendKey not in rasterTemplateLookup:
        raise NotImplementedError(
            f"MapLegendKey {legendKey} does not yet "
            "have an ArcGIS Pro raster template."
        )

    tlogger.info(f"Found {len(murasterFiles)} muraster file(s)")
    tlogger.info(f"__file__ = {__file__}")
    pyzFile = __file__.split(".pyz")[0] + ".pyz"
    tlogger.info(f"Using pyz file: {pyzFile}")

    templateName = (
        "resources/layer_templates/ArcGIS_Pro/"
        + rasterTemplateLookup[legendKey]
    )
    with zipfile.ZipFile(pyzFile, "r") as z:
        tlogger.info(f"Reading template: {templateName}")
        lyrxText = z.read(templateName).decode("utf-8")

    tlogger.info(f"Using raster file: {murasterFileName}")

    resolutionMatch = re.search(
        r"(?:^|_)(\d+(?:\.\d+)?m)(?:_|\.|$)",
        murasterFileName,
        re.IGNORECASE
    )
    if resolutionMatch is None:
        rasterDisplayName = f"{layerDisplayName} - Raster"
    else:
        rasterResolution = resolutionMatch.group(1)
        rasterDisplayName = (
            f"{layerDisplayName} - Raster_{rasterResolution}"
        )

    # Each map unit zone (CONUS, Alaska, Hawaii, Mexico, territories) gets its own raster layer.
    if regionLabel:
        rasterDisplayName = f"{rasterDisplayName} - {regionLabel}"

    # Templates use the physical file name in raster/VAT dataset fields,
    # and a punctuation-safe version in CIMPATH references.
    murasterCimName = re.sub(
        r"[^A-Za-z0-9_]",
        "_",
        murasterFileName
    )
    rasterReplacements = {
        "%MURASTER_NAME%": murasterFileName,
        "%MURASTER_CIM_NAME%": murasterCimName
    }
    for placeholder, value in rasterReplacements.items():
        lyrxText = lyrxText.replace(placeholder, value)

    # Backward compatibility for any older templates still present in a
    # packaged PYZ. Both generic and state-specific seed names are handled.
    for legacyRasterName in (
        "muraster_10m_IN.tif",
        "muraster_10m.tif"
    ):
        lyrxText = lyrxText.replace(
            legacyRasterName,
            murasterFileName
        )
    for legacyCimName in (
        "muraster_10m_IN_tif",
        "muraster_10m_tif"
    ):
        lyrxText = lyrxText.replace(
            legacyCimName,
            murasterCimName
        )

    tlogger.info(
        f"Raster dataset replacement worked = "
        f"{murasterFileName in lyrxText}"
    )
    tlogger.info(
        f"Raster CIM replacement worked = "
        f"{murasterCimName in lyrxText}"
    )
    tlogger.info(
        f"Template loaded successfully. Length={len(lyrxText)}"
    )

    databaseName = os.path.basename(databaseLocation)
    ratingSeries = frame[ratingcolname].dropna()
    if legendKey not in (2, 4, 5, 7, 8):
        ratingSeries = ratingSeries.astype(float)
    if len(ratingSeries) == 0:
        raise ValueError(
            "No rating values available for layer generation."
        )

    tlogger.info(
        f"mapLegendClasses={mapLegendClasses}, "
        f"mapLegendKey={mapLegendKey}"
    )
    tlogger.info(f"mapLegendXml length={len(mapLegendXml)}")

    root = ET.fromstring(mapLegendXml)
    tlogger.info(f"Legend root tag={root.tag}")

    if legendKey == 1:
        (
            root,
            definedClasses,
            showInAscendingOrder
        ) = parseDefinedLegendClasses(mapLegendXml)
        classCount = len(definedClasses)
        if classCount < 1:
            raise ValueError(
                "No defined legend classes are available."
            )
    elif legendKey in (2, 5):
        root, uniqueValues = parseDefinedUniqueValues(
            mapLegendXml
        )
        if legendKey == 2:
            uniqueValues = filterUniqueValuesToData(
                uniqueValues,
                ratingSeries.tolist()
            )
        if legendKey == 5:
            uniqueValues = addNotRatedUniqueValue(
                uniqueValues,
                ratingSeries.tolist()
            )
        classCount = len(uniqueValues)
    elif legendKey == 7:
        root, uniqueValues, progressiveColorRamp = (
            parseProgressiveUniqueValues(
                mapLegendXml, ratingSeries.tolist()
            )
        )
        classCount = len(uniqueValues)
    elif legendKey == 8:
        root, uniqueValues, randomColorRamp = (
            buildXmlOrderedRandomUniqueValues(mapLegendXml)
        )
        classCount = len(uniqueValues)
    elif legendKey == 6:
        root, progressiveClasses, colorSegments = (
            parseProgressiveLegendClasses(mapLegendXml)
        )
        classCount = len(progressiveClasses)
    elif legendKey == 4:
        root, uniqueValues, randomColorRamp = (
            buildDeterministicRandomUniqueValues(
                ratingSeries.tolist(),
                mapLegendXml
            )
        )
        classCount = len(uniqueValues)
    else:
        colorRamp = root.find("ColorRampType")
        if colorRamp is None:
            raise ValueError(
                "ColorRampType was not found in mapLegendXml."
            )

        tlogger.info(
            f"ColorRampType attributes={colorRamp.attrib}"
        )
        lowerColors = colorRamp.findall("LowerColor")
        upperColors = colorRamp.findall("UpperColor")
        tlogger.info(f"LowerColor count={len(lowerColors)}")
        tlogger.info(f"UpperColor count={len(upperColors)}")

        if len(lowerColors) != len(upperColors):
            raise ValueError(
                "ColorRampType contains unequal numbers of "
                "LowerColor and UpperColor elements."
            )
        if len(lowerColors) == 0:
            raise ValueError(
                "ColorRampType contains no color segments."
            )

        colorSegments = []
        for lowerColor, upperColor in zip(
            lowerColors,
            upperColors
        ):
            lowerRgb = (
                int(lowerColor.attrib["red"]),
                int(lowerColor.attrib["green"]),
                int(lowerColor.attrib["blue"])
            )
            upperRgb = (
                int(upperColor.attrib["red"]),
                int(upperColor.attrib["green"]),
                int(upperColor.attrib["blue"])
            )
            colorSegments.append((lowerRgb, upperRgb))
            tlogger.info(
                f"Color segment "
                f"{lowerColor.attrib.get('part')}: "
                f"{lowerRgb} to {upperRgb}"
            )

        if mapLegendClasses is None:
            raise ValueError(
                "mapLegendClasses is null for this rating."
            )
        requestedClassCount = int(mapLegendClasses)
        if requestedClassCount < 1:
            raise ValueError(
                f"Invalid mapLegendClasses value: "
                f"{mapLegendClasses}"
            )

        uniqueValueCount = ratingSeries.nunique()
        if uniqueValueCount < 1:
            raise ValueError(
                "No unique rating values are available for "
                "layer generation."
            )

        breaks = calculateNaturalBreaks(
            ratingSeries.tolist(),
            requestedClassCount
        )
        classCount = len(breaks) - 1
        tlogger.info(
            f"Requested natural-break class count="
            f"{requestedClassCount}"
        )
        tlogger.info(
            f"Generated natural-break class count={classCount}"
        )
        tlogger.info(f"Natural breaks={breaks}")

    ratingTableAlias = "%" + ratingtbname
    replacements = {
        "%DATABASE_NAME%": databaseName,
        "%RATING_TABLE_ALIAS%": ratingTableAlias,
        "%RATING_TABLE%": ratingtbname,
        "%RATING_COLUMN%": ratingcolname,
        "%PCTMU_COLUMN%": pctMUcolname
    }
    for placeholder, value in replacements.items():
        lyrxText = lyrxText.replace(placeholder, value)

    allRasterReplacements = {
        **rasterReplacements,
        **replacements
    }
    unresolvedPlaceholders = [
        placeholder
        for placeholder in allRasterReplacements
        if placeholder in lyrxText
    ]
    unresolvedPlaceholders.extend(
        token for token in re.findall(
            r"%[A-Z][A-Z0-9_]*%",
            lyrxText
        )
        if token not in unresolvedPlaceholders
    )
    if unresolvedPlaceholders:
        raise ValueError(
            "Unresolved raster template placeholders: "
            + ", ".join(unresolvedPlaceholders)
        )

    lyrxJson = json.loads(lyrxText)
    rasterLayerDefinition = lyrxJson["layerDefinitions"][0]

    # Set every critical raster reference explicitly. This is necessary
    # because Keys 5-8 previously retained muraster_10m_IN.tif when the
    # actual state raster had another suffix, such as _DE.
    rasterCimPath = f"CIMPATH=Map/{murasterCimName}.json"
    lyrxJson["layers"][0] = rasterCimPath
    rasterLayerDefinition["uRI"] = rasterCimPath
    rasterLayerDefinition["dataConnection"]["dataset"] = (
        murasterFileName
    )
    rasterAttributeTable = rasterLayerDefinition["attributeTable"]
    rasterAttributeTable["displayField"] = (
        f"{murasterFileName}.vat.VALUE"
    )
    rasterJoinSource = rasterAttributeTable["joins"]["sourceTable"]
    rasterJoinSource["dataset"] = f"{murasterFileName}.vat"

    # Update every native VAT field reference, including OID, VALUE,
    # COUNT, and MUKEY. Joined rating-table fields are left unchanged.
    legacyVatPrefixes = (
        "muraster_10m_IN.tif.vat.",
        "muraster_10m.tif.vat."
    )
    for fieldDescription in rasterAttributeTable.get(
        "fieldDescriptions", []
    ):
        fieldName = fieldDescription.get("fieldName")
        if not isinstance(fieldName, str):
            continue
        for legacyPrefix in legacyVatPrefixes:
            if fieldName.startswith(legacyPrefix):
                fieldDescription["fieldName"] = (
                    f"{murasterFileName}.vat."
                    + fieldName[len(legacyPrefix):]
                )
                break

    rasterLayerDefinition["name"] = rasterDisplayName
    rasterLayerDefinition["description"] = rasterDisplayName
    rasterLayerDefinition["visibility"] = True
    colorizer = rasterLayerDefinition["colorizer"]
    if legendKey in (2, 4, 5, 7, 8):
        # Unique-value layers show only the values in the data, not an "<all other values>" class.
        colorizer["isDefaultColorVisible"] = False
        colorizer["useDefaultColor"] = False
    if legendKey in (2, 4, 5, 7, 8):
        colorizer["fieldName"] = (
            f"main.{ratingTableAlias}.{ratingcolname}"
        )
        colorizer["groups"][0]["heading"] = ratingcolname
        colorizerField = colorizer["fieldName"]
    else:
        colorizer["heading"] = ratingcolname
        colorizerField = colorizer["field"]
    tlogger.info(f"Raster display name={rasterDisplayName}")
    tlogger.info(f"Colorizer field={colorizerField}")
    tlogger.info(
        "Original minimumBreak="
        f"{colorizer.get('minimumBreak')}"
    )
    tlogger.info(
        "Original classBreak count="
        f"{len(colorizer.get('classBreaks', []))}"
    )

    dynamicClassBreaks = []
    if legendKey in (2, 4, 5, 7, 8):
        uniqueClasses = []
        for index, uniqueValue in enumerate(uniqueValues):
            uniqueClass = {
                "type": "CIMRasterUniqueValueClass",
                "values": [uniqueValue["value"]],
                "label": uniqueValue["label"],
                "color": (
                    uniqueValue["color"]
                    if isinstance(uniqueValue["color"], dict)
                    else {
                        "type": "CIMRGBColor",
                        "values": uniqueValue["color"]
                    }
                ),
                "editable": True,
                "visible": True
            }
            uniqueClasses.append(uniqueClass)
            tlogger.info(
                f"Defined raster unique value {index}: "
                f"value={uniqueValue['value']}, "
                f"label={uniqueValue['label']}, "
                f"color={uniqueValue['color']}"
            )
        colorizer["groups"] = [{
            "type": "CIMRasterUniqueValueGroup",
            "classes": uniqueClasses,
            "heading": ratingcolname
        }]
        if legendKey in (4, 8):
            colorizer["colorRamp"] = randomColorRamp
        elif legendKey == 7:
            colorizer["colorRamp"] = progressiveColorRamp
        if legendKey in (7, 8):
            colorizer["isDefaultColorVisible"] = False
    elif legendKey == 6:
        colorizer["classificationMethod"] = "Manual"
        colorizer["showInAscendingOrder"] = True
        colorizer.pop("minimumBreak", None)
        for index, progressiveClass in enumerate(progressiveClasses):
            classBreak = {
                "type": "CIMRasterClassBreak",
                "upperBound": float(progressiveClass["upper"]),
                "label": progressiveClass["label"],
                "color": {
                    "type": "CIMRGBColor",
                    "values": progressiveClass["color"]
                }
            }
            dynamicClassBreaks.append(classBreak)
            tlogger.info(
                f"Progressive raster break {index}: "
                f"lower={progressiveClass['lower']}, "
                f"upper={progressiveClass['upper']}, "
                f"label={progressiveClass['label']}, "
                f"color={progressiveClass['color']}"
            )
    elif legendKey == 1:
        colorizer["classificationMethod"] = "Manual"
        colorizer["showInAscendingOrder"] = (
            showInAscendingOrder
        )
        colorizer.pop("minimumBreak", None)

        for index, definedClass in enumerate(definedClasses):
            classBreak = {
                "type": "CIMRasterClassBreak",
                "upperBound": float(definedClass["upper"]),
                "label": definedClass["label"],
                "color": {
                    "type": "CIMRGBColor",
                    "values": definedClass["color"]
                }
            }
            dynamicClassBreaks.append(classBreak)
            tlogger.info(
                f"Defined raster break {index}: "
                f"lower={definedClass['lower']}, "
                f"upper={definedClass['upper']}, "
                f"label={definedClass['label']}, "
                f"color={definedClass['color']}"
            )
    else:
        colorizer["classificationMethod"] = "NaturalBreaks"
        colorizer["showInAscendingOrder"] = True
        colorizer["minimumBreak"] = float(breaks[0])

        for i in range(classCount):
            lower = float(breaks[i])
            upper = float(breaks[i + 1])
            if i == 0:
                label = f"<= {upper:g}"
            else:
                label = f"> {lower:g} and <= {upper:g}"

            if classCount == 1:
                colorPosition = 0.5
            else:
                colorPosition = i / (classCount - 1)

            red, green, blue = interpolateLegendColor(
                colorSegments,
                colorPosition
            )
            classBreak = {
                "type": "CIMRasterClassBreak",
                "upperBound": upper,
                "label": label,
                "color": {
                    "type": "CIMRGBColor",
                    "values": [red, green, blue, 100.0]
                }
            }
            dynamicClassBreaks.append(classBreak)
            tlogger.info(
                f"Break {i}: lowerBound={lower}, "
                f"upperBound={upper}, label={label}, "
                f"color={classBreak['color']['values']}"
            )

    if legendKey in (2, 4, 5, 7, 8):
        tlogger.info(
            "Generated raster unique-value count="
            f"{len(colorizer['groups'][0]['classes'])}"
        )
    else:
        colorizer["classBreaks"] = dynamicClassBreaks
        tlogger.info(
            "Generated classBreak count="
            f"{len(colorizer['classBreaks'])}"
        )

    safeRasterFileName = re.sub(
        r'[<>:"/\\|?*]+', "_", rasterDisplayName
    ).strip().rstrip(".")
    layerFileName = safeRasterFileName + ".lyrx"
    layerFilePath = os.path.join(
        rasterMapsFolder,
        layerFileName
    )
    lyrxJson = matchLayerFileVersion(lyrxJson)
    with open(layerFilePath, "w", encoding="utf-8") as file:
        json.dump(lyrxJson, file, indent=2)

    createdLayers.append("arcgis-raster")
    tlogger.info(
        f"Created ArcGIS Pro raster layer file: "
        f"{layerFilePath}"
    )
    return layerFilePath



def createQgisVectorLayerFile(
    databaseLocation,
    ratingtbname,
    ratingcolname,
    qgisVectorMapsFolder,
    frame,
    mapLegendClasses,
    mapLegendKey,
    mapLegendXml,
    layerDisplayName
):
    """Create a joined QGIS vector QLR for MapLegendKeys 1 through 8."""
    import colorsys
    import copy
    import os
    import re
    import uuid
    import zipfile
    import xml.etree.ElementTree as QET

    legendKey = int(mapLegendKey)
    qgisTemplateLookup = {
        1: "mupolygon_QGIS_Custom_Classes_Defined.txt",
        2: "mupolygon_QGIS_Custom_Unique_Values_Defined.txt",
        3: "mupolygon_QGIS_Natural_Break_Classes_Progressive_Spectrum_Full_Bright.txt",
        4: "mupolygon_QGIS_Unique_Values_Random_Basic_Random.txt",
        5: "mupolygon_QGIS_Stoplight_Interpretation_Defined.txt",
        6: "mupolygon_QGIS_Custom_Classes_Progressive_Spectrum_Full_Bright.txt",
        7: "mupolygon_QGIS_Custom_Unique_Values_Progressive_Spectrum_Full_Bright.txt",
        8: "mupolygon_QGIS_Custom_Unique_Values_Random_Basic_Random.txt"
    }
    if legendKey not in qgisTemplateLookup:
        raise NotImplementedError(
            f"MapLegendKey {legendKey} does not have a QGIS vector template."
        )

    pyzFile = __file__.split(".pyz")[0] + ".pyz"
    templateName = (
        "resources/layer_templates/QGIS/"
        + qgisTemplateLookup[legendKey]
    )
    tlogger.info(f"Reading QGIS vector template: {templateName}")
    with zipfile.ZipFile(pyzFile, "r") as z:
        qlrText = z.read(templateName).decode("utf-8")

    qgisDatabasePath = os.path.abspath(databaseLocation).replace("\\", "/")
    qgisLayerDisplayName = f"{layerDisplayName} - Vector"
    replacements = {
        "%DATABASE_PATH%": qgisDatabasePath,
        "%RATING_TABLE%": ratingtbname,
        "%RATING_COLUMN%": ratingcolname,
        "%LAYER_DISPLAY_NAME%": qgisLayerDisplayName
    }
    for placeholder, value in replacements.items():
        qlrText = qlrText.replace(placeholder, value)
    unresolved = [key for key in replacements if key in qlrText]
    if unresolved:
        raise ValueError(
            "Unresolved QGIS template placeholders: " + ", ".join(unresolved)
        )

    root = QET.fromstring(qlrText)
    qgisMapLayers = root.findall("./maplayers/maplayer")
    ratingLayer = next((x for x in qgisMapLayers if x.get("geometry") == "No geometry"), None)
    polygonLayer = next((x for x in qgisMapLayers if x.get("geometry") == "Polygon"), None)
    if ratingLayer is None or polygonLayer is None:
        raise ValueError("QGIS template must contain rating and polygon layers.")

    ratingLayerId = "rating_" + uuid.uuid4().hex
    polygonLayerId = "mupolygon_" + uuid.uuid4().hex
    ratingLayer.find("id").text = ratingLayerId
    polygonLayer.find("id").text = polygonLayerId
    for treeLayer in root.findall("./layer-tree-group/layer-tree-layer"):
        source = treeLayer.get("source", "")
        if f"layername={ratingtbname}" in source:
            treeLayer.set("id", ratingLayerId)
        elif "layername=mupolygon" in source:
            treeLayer.set("id", polygonLayerId)
    joinNode = polygonLayer.find("./vectorjoins/join")
    joinNode.set("joinLayerId", ratingLayerId)
    joinNode.set("prefix", ratingtbname + "_")

    oldRenderer = polygonLayer.find("renderer-v2")
    if oldRenderer is None:
        raise ValueError("QGIS template renderer was not found.")
    templateSymbol = oldRenderer.find("./symbols/symbol")
    if templateSymbol is None:
        raise ValueError("QGIS template symbol was not found.")
    templateSymbol = copy.deepcopy(templateSymbol)
    polygonLayer.remove(oldRenderer)

    ratingSeries = frame[ratingcolname].dropna()
    if len(ratingSeries) == 0:
        raise ValueError("No rating values are available for QGIS generation.")

    def qgisRgb(color):
        if isinstance(color, dict):
            vals = color.get("values", [130, 130, 130, 100])
            if color.get("type") == "CIMHSVColor":
                red, green, blue = colorsys.hsv_to_rgb(
                    (float(vals[0]) % 360.0) / 360.0,
                    float(vals[1]) / 100.0,
                    float(vals[2]) / 100.0
                )
                return round(red * 255), round(green * 255), round(blue * 255)
            return round(vals[0]), round(vals[1]), round(vals[2])
        return round(color[0]), round(color[1]), round(color[2])

    def makeSymbol(index, color):
        symbol = copy.deepcopy(templateSymbol)
        symbol.set("name", str(index))
        colorOption = symbol.find(
            ".//layer[@class='SimpleFill']/Option/Option[@name='color']"
        )
        red, green, blue = qgisRgb(color)
        colorOption.set("value", f"{red},{green},{blue},255")
        for layer in symbol.findall(".//layer"):
            layer.set("id", "{" + str(uuid.uuid4()) + "}")
        return symbol

    fieldName = f"{ratingtbname}_{ratingcolname}"
    if legendKey in (2, 4, 5, 7, 8):
        if legendKey in (2, 5):
            _, items = parseDefinedUniqueValues(mapLegendXml)
            if legendKey == 2:
                items = filterUniqueValuesToData(items, ratingSeries.tolist())
            if legendKey == 5:
                items = addNotRatedUniqueValue(items, ratingSeries.tolist())
        elif legendKey == 4:
            _, items, _ = buildDeterministicRandomUniqueValues(
                ratingSeries.tolist(), mapLegendXml
            )
        elif legendKey == 7:
            _, items, _ = parseProgressiveUniqueValues(
                mapLegendXml, ratingSeries.tolist()
            )
        else:
            _, items, _ = buildXmlOrderedRandomUniqueValues(mapLegendXml)

        renderer = QET.Element("renderer-v2", {
            "type": "categorizedSymbol", "attr": fieldName,
            "symbollevels": "0", "forceraster": "0",
            "enableorderby": "0", "referencescale": "-1"
        })
        categories = QET.SubElement(renderer, "categories")
        symbols = QET.SubElement(renderer, "symbols")
        for index, item in enumerate(items):
            value = item["value"]
            QET.SubElement(categories, "category", {
                "value": str(value), "label": str(item["label"]),
                "symbol": str(index), "render": "true",
                "type": "string", "uuid": "{" + str(uuid.uuid4()) + "}"
            })
            symbols.append(makeSymbol(index, item["color"]))
        source = QET.SubElement(renderer, "source-symbol")
        source.append(makeSymbol(0, [190, 178, 151, 100]))
        rampType = "randomcolors" if legendKey in (4, 8) else "gradient"
        QET.SubElement(renderer, "colorramp", {"type": rampType, "name": "[source]"})
    else:
        if legendKey == 1:
            _, items, _ = parseDefinedLegendClasses(mapLegendXml)
            methodId = "Custom"
        elif legendKey == 6:
            _, items, _ = parseProgressiveLegendClasses(mapLegendXml)
            methodId = "Custom"
        else:
            requested = int(mapLegendClasses)
            breaks = calculateNaturalBreaks(ratingSeries.astype(float).tolist(), requested)
            xmlRoot = ET.fromstring(mapLegendXml)
            ramp = xmlRoot.find("ColorRampType")
            lows = ramp.findall("LowerColor")
            highs = ramp.findall("UpperColor")
            segments = []
            for low, high in zip(lows, highs):
                segments.append((
                    (int(low.get("red")), int(low.get("green")), int(low.get("blue"))),
                    (int(high.get("red")), int(high.get("green")), int(high.get("blue")))
                ))
            items = []
            count = len(breaks) - 1
            for index in range(count):
                lower, upper = float(breaks[index]), float(breaks[index + 1])
                position = 0.5 if count == 1 else index / (count - 1)
                red, green, blue = interpolateLegendColor(segments, position)
                label = f"<= {upper:g}" if index == 0 else f"> {lower:g} and <= {upper:g}"
                items.append({"lower": lower, "upper": upper, "label": label,
                              "color": [red, green, blue, 100]})
            methodId = "Jenks"

        renderer = QET.Element("renderer-v2", {
            "type": "graduatedSymbol", "attr": fieldName,
            "graduatedMethod": "GraduatedColor", "symbollevels": "0",
            "forceraster": "0", "enableorderby": "0", "referencescale": "-1"
        })
        ranges = QET.SubElement(renderer, "ranges")
        symbols = QET.SubElement(renderer, "symbols")
        for index, item in enumerate(items):
            QET.SubElement(ranges, "range", {
                "lower": f"{float(item['lower']):.15f}",
                "upper": f"{float(item['upper']):.15f}",
                "label": str(item["label"]), "symbol": str(index),
                "render": "true", "uuid": "{" + str(uuid.uuid4()) + "}"
            })
            symbols.append(makeSymbol(index, item["color"]))
        source = QET.SubElement(renderer, "source-symbol")
        source.append(makeSymbol(0, [190, 178, 151, 100]))
        QET.SubElement(renderer, "colorramp", {"type": "gradient", "name": "[source]"})
        method = QET.SubElement(renderer, "classificationMethod", {"id": methodId})
        QET.SubElement(method, "symmetricMode", {
            "enabled": "0", "symmetrypoint": "0", "astride": "0"
        })
        QET.SubElement(method, "labelFormat", {
            "format": "%1 - %2", "labelprecision": "6",
            "trimtrailingzeroes": "1"
        })
        QET.SubElement(QET.SubElement(method, "parameters"), "Option")
        QET.SubElement(method, "extraInformation")

    polygonLayer.insert(list(polygonLayer).index(joinNode.getparent()) + 1 if False else 6, renderer)
    # ElementTree has no parent pointers; ensure renderer follows vectorjoins.
    if renderer not in list(polygonLayer):
        polygonLayer.append(renderer)

    safeName = re.sub(r'[<>:"/\\|?*]+', "_", qgisLayerDisplayName).strip().rstrip(".")
    layerFilePath = os.path.join(qgisVectorMapsFolder, safeName + ".qlr")
    QET.indent(root, space="  ")
    output = ('<?xml version="1.0" encoding="UTF-8"?>\n'
              '<!DOCTYPE qgis-layer-definition>\n'
              + QET.tostring(root, encoding="unicode"))
    with open(layerFilePath, "w", encoding="utf-8") as file:
        file.write(output)
    tlogger.info(f"Created QGIS vector layer file: {layerFilePath}")
    return layerFilePath

def createVectorLayerFile(
    databaseLocation,
    ratingtbname,
    ratingcolname,
    pctMUcolname,
    vectorMapsFolder,
    frame,
    mapLegendClasses,
    mapLegendKey,
    mapLegendXml,
    layerDisplayName
):
    import copy
    import json
    import os
    import zipfile

    pyzFile = __file__.split(".pyz")[0] + ".pyz"
    (status, conn, errorMessage) = DlUtilities.create_connection(
        databaseLocation
    )
    if not status:
        raise Exception(errorMessage)

    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                min_x,
                min_y,
                max_x,
                max_y,
                srs_id
            FROM gpkg_contents
            WHERE table_name = 'mupolygon'
        """)
        extentRow = cursor.fetchone()
        if extentRow is None:
            raise ValueError(
                "Could not find mupolygon extent in gpkg_contents"
            )
        minX, minY, maxX, maxY, srsId = extentRow
    finally:
        conn.close()

    legendKey = int(mapLegendKey)
    vectorTemplateLookup = {
        1: (
            "mupolygon_ArcGIS_Pro_"
            "Custom_Classes_Defined.txt"
        ),
        2: (
            "mupolygon_ArcGIS_Pro_"
            "Custom_Unique_Values_Defined.txt"
        ),
        3: (
            "mupolygon_ArcGIS_Pro_"
            "Natural_Break_Classes_"
            "Progressive_Spectrum_Full_Bright.txt"
        ),
        4: (
            "mupolygon_ArcGIS_Pro_"
            "Unique_Values_Random_Basic_Random.txt"
        ),
        5: (
            "mupolygon_ArcGIS_Pro_"
            "Stoplight_Interpretation_Defined.txt"
        ),
        6: (
            "mupolygon_ArcGIS_Pro_"
            "Custom_Classes_Progressive_"
            "Spectrum_Full_Bright.txt"
        ),
        7: (
            "mupolygon_ArcGIS_Pro_"
            "Custom_Unique_Values_Progressive_"
            "Spectrum_Full_Bright.txt"
        ),
        8: (
            "mupolygon_ArcGIS_Pro_"
            "Custom_Unique_Values_Random_"
            "Basic_Random.txt"
        )
    }
    if legendKey not in vectorTemplateLookup:
        raise NotImplementedError(
            f"MapLegendKey {legendKey} does not yet "
            "have an ArcGIS Pro vector template."
        )

    templateName = (
        "resources/layer_templates/ArcGIS_Pro/"
        + vectorTemplateLookup[legendKey]
    )
    tlogger.info(f"Reading vector template: {templateName}")
    with zipfile.ZipFile(pyzFile, "r") as z:
        lyrxText = z.read(templateName).decode("utf-8")

    databaseName = os.path.basename(databaseLocation)
    ratingTableAlias = "%" + ratingtbname
    replacements = {
        "%DATABASE_NAME%": databaseName,
        "%RATING_TABLE_ALIAS%": ratingTableAlias,
        "%RATING_TABLE%": ratingtbname,
        "%RATING_COLUMN%": ratingcolname,
        "%PCTMU_COLUMN%": pctMUcolname
    }
    for placeholder, value in replacements.items():
        lyrxText = lyrxText.replace(placeholder, value)

    unresolvedPlaceholders = [
        placeholder
        for placeholder in replacements
        if placeholder in lyrxText
    ]
    if unresolvedPlaceholders:
        raise ValueError(
            "Unresolved vector template placeholders: "
            + ", ".join(unresolvedPlaceholders)
        )

    vectorLyrxJson = json.loads(lyrxText)
    ratingSeries = frame[ratingcolname].dropna()
    if legendKey not in (2, 4, 5, 7, 8):
        ratingSeries = ratingSeries.astype(float)
    if len(ratingSeries) == 0:
        raise ValueError(
            "No rating values are available for "
            "vector layer generation."
        )

    if legendKey == 1:
        (
            root,
            definedClasses,
            showInAscendingOrder
        ) = parseDefinedLegendClasses(mapLegendXml)
        classCount = len(definedClasses)
        if classCount < 1:
            raise ValueError(
                "No defined legend classes are available."
            )
    elif legendKey in (2, 5):
        root, uniqueValues = parseDefinedUniqueValues(
            mapLegendXml
        )
        if legendKey == 2:
            uniqueValues = filterUniqueValuesToData(
                uniqueValues,
                ratingSeries.tolist()
            )
        if legendKey == 5:
            uniqueValues = addNotRatedUniqueValue(
                uniqueValues,
                ratingSeries.tolist()
            )
        classCount = len(uniqueValues)
    elif legendKey == 7:
        root, uniqueValues, progressiveColorRamp = (
            parseProgressiveUniqueValues(
                mapLegendXml, ratingSeries.tolist()
            )
        )
        classCount = len(uniqueValues)
    elif legendKey == 8:
        root, uniqueValues, randomColorRamp = (
            buildXmlOrderedRandomUniqueValues(mapLegendXml)
        )
        classCount = len(uniqueValues)
    elif legendKey == 6:
        root, progressiveClasses, colorSegments = (
            parseProgressiveLegendClasses(mapLegendXml)
        )
        classCount = len(progressiveClasses)
    elif legendKey == 4:
        root, uniqueValues, randomColorRamp = (
            buildDeterministicRandomUniqueValues(
                ratingSeries.tolist(),
                mapLegendXml
            )
        )
        classCount = len(uniqueValues)
    else:
        if mapLegendClasses is None:
            raise ValueError(
                "mapLegendClasses is null for this rating."
            )
        requestedClassCount = int(mapLegendClasses)
        if requestedClassCount < 1:
            raise ValueError(
                f"Invalid mapLegendClasses value: "
                f"{mapLegendClasses}"
            )

        breaks = calculateNaturalBreaks(
            ratingSeries.tolist(),
            requestedClassCount
        )
        classCount = len(breaks) - 1
        tlogger.info(f"Vector natural breaks={breaks}")
        tlogger.info(f"Vector class count={classCount}")

        root = ET.fromstring(mapLegendXml)
        colorRamp = root.find("ColorRampType")
        if colorRamp is None:
            raise ValueError(
                "ColorRampType was not found in mapLegendXml."
            )
        lowerColors = colorRamp.findall("LowerColor")
        upperColors = colorRamp.findall("UpperColor")
        if len(lowerColors) != len(upperColors):
            raise ValueError(
                "ColorRampType contains unequal numbers of "
                "LowerColor and UpperColor elements."
            )
        if len(lowerColors) == 0:
            raise ValueError(
                "ColorRampType contains no color segments."
            )

        colorSegments = []
        for lowerColor, upperColor in zip(
            lowerColors,
            upperColors
        ):
            lowerRgb = (
                int(lowerColor.attrib["red"]),
                int(lowerColor.attrib["green"]),
                int(lowerColor.attrib["blue"])
            )
            upperRgb = (
                int(upperColor.attrib["red"]),
                int(upperColor.attrib["green"]),
                int(upperColor.attrib["blue"])
            )
            colorSegments.append((lowerRgb, upperRgb))

    vectorDisplayName = f"{layerDisplayName} - Vector"
    vectorLayerDefinition = vectorLyrxJson["layerDefinitions"][0]
    vectorLayerDefinition["name"] = vectorDisplayName
    vectorLayerDefinition["description"] = vectorDisplayName
    vectorLayerDefinition["visibility"] = True
    renderer = vectorLayerDefinition["renderer"]
    if legendKey in (2, 4, 5, 7, 8):
        # Unique-value layers show only the values in the data, not an "<all other values>" class.
        renderer["isDefaultSymbolVisible"] = False
    tlogger.info(f"Vector display name={vectorDisplayName}")
    dynamicVectorBreaks = []

    if legendKey in (2, 4, 5, 7, 8):
        renderer["fields"] = [
            f"main.{ratingTableAlias}.{ratingcolname}"
        ]
        templateClasses = (
            renderer.get("groups", [{}])[0]
            .get("classes", [])
        )
        if len(templateClasses) == 0:
            raise ValueError(
                "The vector unique-value template contains "
                "no renderer classes."
            )
        templateSymbol = copy.deepcopy(
            templateClasses[0]["symbol"]
        )
        uniqueClasses = []
        for index, uniqueValue in enumerate(uniqueValues):
            classSymbol = copy.deepcopy(templateSymbol)
            symbolLayers = (
                classSymbol["symbol"]["symbolLayers"]
            )
            fillLayer = next(
                (
                    symbolLayer
                    for symbolLayer in symbolLayers
                    if symbolLayer.get("type") == "CIMSolidFill"
                ),
                None
            )
            if fillLayer is None:
                raise ValueError(
                    "No CIMSolidFill was found in the "
                    "vector unique-value template symbol."
                )
            fillLayer["color"] = (
                uniqueValue["color"]
                if isinstance(uniqueValue["color"], dict)
                else {
                    "type": "CIMRGBColor",
                    "values": uniqueValue["color"]
                }
            )
            uniqueClass = {
                "type": "CIMUniqueValueClass",
                "label": uniqueValue["label"],
                "patch": "Default",
                "symbol": classSymbol,
                "values": [{
                    "type": "CIMUniqueValue",
                    "fieldValues": [uniqueValue["value"]]
                }],
                "visible": True
            }
            uniqueClasses.append(uniqueClass)
            tlogger.info(
                f"Defined vector unique value {index}: "
                f"value={uniqueValue['value']}, "
                f"label={uniqueValue['label']}, "
                f"color={uniqueValue['color']}"
            )
        renderer["groups"] = [{
            "type": "CIMUniqueValueGroup",
            "classes": uniqueClasses,
            "heading": ratingcolname
        }]
        if legendKey in (4, 8):
            renderer["colorRamp"] = randomColorRamp
        elif legendKey == 7:
            renderer["colorRamp"] = progressiveColorRamp
        if legendKey in (7, 8):
            renderer["isDefaultSymbolVisible"] = False
    else:
        renderer["field"] = (
            f"main.{ratingTableAlias}.{ratingcolname}"
        )
        renderer["heading"] = ratingcolname
        templateBreaks = renderer.get("breaks", [])
        if len(templateBreaks) == 0:
            raise ValueError(
                "The vector template contains no renderer breaks."
            )
        templateSymbol = copy.deepcopy(
            templateBreaks[0]["symbol"]
        )

    if legendKey == 6:
        renderer["classificationMethod"] = "Manual"
        renderer["showInAscendingOrder"] = True
        renderer.pop("minimumBreak", None)
        for index, progressiveClass in enumerate(progressiveClasses):
            classSymbol = copy.deepcopy(templateSymbol)
            symbolLayers = classSymbol["symbol"]["symbolLayers"]
            fillLayer = next(
                (
                    symbolLayer
                    for symbolLayer in symbolLayers
                    if symbolLayer.get("type") == "CIMSolidFill"
                ),
                None
            )
            if fillLayer is None:
                raise ValueError(
                    "No CIMSolidFill was found in the "
                    "vector template symbol."
                )
            fillLayer["color"] = {
                "type": "CIMRGBColor",
                "values": progressiveClass["color"]
            }
            dynamicVectorBreaks.append({
                "type": "CIMClassBreak",
                "label": progressiveClass["label"],
                "patch": "Default",
                "symbol": classSymbol,
                "upperBound": float(progressiveClass["upper"])
            })
            tlogger.info(
                f"Progressive vector break {index}: "
                f"lower={progressiveClass['lower']}, "
                f"upper={progressiveClass['upper']}, "
                f"label={progressiveClass['label']}, "
                f"color={progressiveClass['color']}"
            )
    elif legendKey == 1:
        renderer["classificationMethod"] = "Manual"

        renderer["showInAscendingOrder"] = (
            showInAscendingOrder
        )

        renderer.pop(
            "minimumBreak",
            None
        )

        # Keep the template color ramp and label behavior. ArcGIS Pro
        # stores vector class breaks in ascending numeric order. For a
        # descending Defined legend, assign colors in the opposite order
        # while labels and upper bounds stay in ascending numeric order.
        for index, definedClass in enumerate(definedClasses):
            if showInAscendingOrder:
                vectorColor = definedClass["color"]
            else:
                vectorColor = definedClasses[
                    len(definedClasses) - 1 - index
                ]["color"]

            classSymbol = copy.deepcopy(templateSymbol)
            symbolLayers = classSymbol["symbol"]["symbolLayers"]
            fillLayer = next(
                (
                    symbolLayer
                    for symbolLayer in symbolLayers
                    if symbolLayer.get("type") == "CIMSolidFill"
                ),
                None
            )
            if fillLayer is None:
                raise ValueError(
                    "No CIMSolidFill was found in the "
                    "vector template symbol."
                )

            fillLayer["color"] = {
                "type": "CIMRGBColor",
                "values": vectorColor
            }

            classBreak = {
                "type": "CIMClassBreak",
                "label": definedClass["label"],
                "patch": "Default",
                "symbol": classSymbol,
                "upperBound": float(definedClass["upper"])
            }
            dynamicVectorBreaks.append(classBreak)

            tlogger.info(
                f"Defined vector break {index}: "
                f"lower={definedClass['lower']}, "
                f"upper={definedClass['upper']}, "
                f"label={definedClass['label']}, "
                f"sourceColor={definedClass['color']}, "
                f"vectorColor={vectorColor}"
            )

    elif legendKey == 3:
        renderer["classificationMethod"] = "NaturalBreaks"
        renderer["showInAscendingOrder"] = True
        renderer["minimumBreak"] = float(breaks[0])

        for i in range(classCount):
            lower = float(breaks[i])
            upper = float(breaks[i + 1])
            if i == 0:
                label = f"<= {upper:g}"
            else:
                label = f"> {lower:g} and <= {upper:g}"

            if classCount == 1:
                colorPosition = 0.5
            else:
                colorPosition = i / (classCount - 1)

            red, green, blue = interpolateLegendColor(
                colorSegments,
                colorPosition
            )
            classSymbol = copy.deepcopy(templateSymbol)
            symbolLayers = classSymbol["symbol"]["symbolLayers"]
            fillLayer = next(
                (
                    symbolLayer
                    for symbolLayer in symbolLayers
                    if symbolLayer.get("type") == "CIMSolidFill"
                ),
                None
            )
            if fillLayer is None:
                raise ValueError(
                    "No CIMSolidFill was found in the "
                    "vector template symbol."
                )
            fillLayer["color"] = {
                "type": "CIMRGBColor",
                "values": [red, green, blue, 100.0]
            }
            classBreak = {
                "type": "CIMClassBreak",
                "label": label,
                "patch": "Default",
                "symbol": classSymbol,
                "upperBound": upper
            }
            dynamicVectorBreaks.append(classBreak)
            tlogger.info(
                f"Vector break {i}: lower={lower}, "
                f"upper={upper}, label={label}, "
                f"color={[red, green, blue, 100.0]}"
            )

    if legendKey in (2, 4, 5, 7, 8):
        tlogger.info(
            "Generated vector unique-value count="
            f"{len(renderer['groups'][0]['classes'])}"
        )
    else:
        renderer["breaks"] = dynamicVectorBreaks
        tlogger.info(
            "Generated vector class-break count="
            f"{len(renderer['breaks'])}"
        )

    sourceTable = (
        vectorLyrxJson["layerDefinitions"][0]
        ["featureTable"]
        ["dataConnection"]
        ["sourceTable"]
    )
    sourceTable["extent"]["xmin"] = float(minX)
    sourceTable["extent"]["ymin"] = float(minY)
    sourceTable["extent"]["xmax"] = float(maxX)
    sourceTable["extent"]["ymax"] = float(maxY)
    sourceTable["srid"] = str(srsId)
    sourceTable["spatialReference"]["wkid"] = int(srsId)
    sourceTable["spatialReference"]["latestWkid"] = int(srsId)
    sourceTable["extent"]["spatialReference"]["wkid"] = int(
        srsId
    )
    sourceTable["extent"]["spatialReference"][
        "latestWkid"
    ] = int(srsId)

    tlogger.info(
        f"Vector extent: {minX}, {minY}, {maxX}, {maxY}"
    )
    tlogger.info(f"Vector SRID={srsId}")

    import re
    safeVectorFileName = re.sub(
        r'[<>:"/\\|?*]+', "_", vectorDisplayName
    ).strip().rstrip(".")
    layerFileName = safeVectorFileName + ".lyrx"
    layerFilePath = os.path.join(
        vectorMapsFolder,
        layerFileName
    )
    vectorLyrxJson = matchLayerFileVersion(vectorLyrxJson)
    with open(layerFilePath, "w", encoding="utf-8") as file:
        json.dump(vectorLyrxJson, file, indent=2)

    tlogger.info(
        f"Created ArcGIS Pro vector layer file: "
        f"{layerFilePath}"
    )
    return layerFilePath


#Supporting methods
def filterUniqueValuesToData(uniqueValues, ratingValues):
    """
    Keep only the MapLegendKey 2 classes that occur in the rating data, so the
    legend lists the values present rather than every choice in the legend XML.
    Numeric values compare as numbers ("1" matches 1.0); text compares
    case-insensitively. If no class matches, the full list is kept.
    """
    def matchKey(value):
        if value is None:
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return ("text", str(value).strip().casefold())
        if number != number:  # NaN
            return None
        return ("number", number)

    actualKeys = {matchKey(value) for value in ratingValues} - {None}
    filtered = [
        item for item in uniqueValues
        if matchKey(item["value"]) in actualKeys
    ]
    if len(filtered) == 0:
        tlogger.warning(
            "No MapLegendKey 2 classes matched the rating data; "
            "keeping the full legend."
        )
        return uniqueValues
    tlogger.info(
        f"MapLegendKey 2 classes kept: {len(filtered)} of {len(uniqueValues)}"
    )
    return filtered

def addNotRatedUniqueValue(uniqueValues, ratingValues):
    """Add the explicit gray Not rated class only when present in data."""
    existingValues = {
        str(item["value"]).strip().casefold()
        for item in uniqueValues
    }
    actualValues = {
        str(value).strip().casefold()
        for value in ratingValues
    }
    if "not rated" in actualValues and "not rated" not in existingValues:
        uniqueValues = list(uniqueValues)
        uniqueValues.append({
            "value": "Not rated",
            "label": "Not rated",
            "order": len(uniqueValues) + 1,
            "color": [178, 178, 178, 100.0]
        })
        tlogger.info(
            "Added explicit Not rated class using gray "
            "RGB [178, 178, 178, 100]."
        )
    return uniqueValues

def buildDeterministicRandomUniqueValues(values, mapLegendXml):
    """Build stable MapLegendKey 4 HSV colors for raster and vector."""
    import hashlib

    root = ET.fromstring(mapLegendXml)
    colorRamp = root.find("ColorRampType")
    if colorRamp is None:
        raise ValueError(
            "ColorRampType was not found in mapLegendXml."
        )
    if colorRamp.attrib.get("name") != "Random":
        raise ValueError(
            "Expected a Random color ramp for mapLegendKey 4, "
            f"but found {colorRamp.attrib.get('name')}."
        )
    valuesNode = colorRamp.find("Values")
    saturationNode = colorRamp.find("Saturation")
    hueNode = colorRamp.find("Hue")
    if (
        valuesNode is None
        or saturationNode is None
        or hueNode is None
    ):
        raise ValueError(
            "MapLegendKey 4 requires Values, Saturation, "
            "and Hue elements."
        )
    valueMin = float(valuesNode.attrib["min"])
    valueMax = float(valuesNode.attrib["max"])
    saturationMin = float(saturationNode.attrib["min"])
    saturationMax = float(saturationNode.attrib["max"])
    hueStart = float(hueNode.attrib["start"])
    hueEnd = float(hueNode.attrib["end"])
    if valueMin > valueMax:
        valueMin, valueMax = valueMax, valueMin
    if saturationMin > saturationMax:
        saturationMin, saturationMax = (
            saturationMax,
            saturationMin
        )
    if hueStart > hueEnd:
        hueStart, hueEnd = hueEnd, hueStart

    uniqueValues = sorted(
        {str(value) for value in values},
        key=lambda value: (value.casefold(), value)
    )
    if len(uniqueValues) == 0:
        raise ValueError(
            "No unique rating values are available for "
            "mapLegendKey 4."
        )

    def stableUnit(value, channel):
        digest = hashlib.sha256(
            f"{channel}|{value}".encode("utf-8")
        ).digest()
        integer = int.from_bytes(digest[:8], "big")
        return integer / float((1 << 64) - 1)

    generatedValues = []
    for order, value in enumerate(uniqueValues, start=1):
        hue = hueStart + (
            (hueEnd - hueStart) * stableUnit(value, "hue")
        )
        saturation = saturationMin + (
            (saturationMax - saturationMin)
            * stableUnit(value, "saturation")
        )
        brightness = valueMin + (
            (valueMax - valueMin) * stableUnit(value, "value")
        )
        color = {
            "type": "CIMHSVColor",
            "values": [
                round(hue, 6),
                round(saturation, 6),
                round(brightness, 6),
                100.0
            ]
        }
        generatedValues.append({
            "value": value,
            "label": value,
            "order": order,
            "color": color
        })
        tlogger.info(
            f"Random unique value {order - 1}: "
            f"value={value}, color={color['values']}"
        )

    randomColorRamp = {
        "type": "CIMRandomHSVColorRamp",
        "colorSpace": {
            "type": "CIMICCColorSpace",
            "url": "Default RGB"
        },
        "minH": hueStart,
        "maxH": hueEnd,
        "minS": saturationMin,
        "maxS": saturationMax,
        "minV": valueMin,
        "maxV": valueMax,
        "minAlpha": 100,
        "maxAlpha": 100
    }
    return root, generatedValues, randomColorRamp

def parseProgressiveUniqueValues(mapLegendXml, ratingValues):
    """Parse Key 7 XML values and assign progressive ramp colors."""
    root = ET.fromstring(mapLegendXml)
    colorRamp = root.find("ColorRampType")
    if colorRamp is None or colorRamp.attrib.get("name") != "Progressive":
        raise ValueError("MapLegendKey 7 requires a Progressive color ramp.")
    lowerColors = colorRamp.findall("LowerColor")
    upperColors = colorRamp.findall("UpperColor")
    if len(lowerColors) != len(upperColors) or len(lowerColors) == 0:
        raise ValueError("Progressive ramp color segments are invalid.")
    segments = []
    for low, high in zip(lowerColors, upperColors):
        segments.append(((int(low.attrib["red"]), int(low.attrib["green"]), int(low.attrib["blue"])), (int(high.attrib["red"]), int(high.attrib["green"]), int(high.attrib["blue"]))))
    actualByNumber = {}
    for value in ratingValues:
        try:
            actualByNumber[float(value)] = value
        except (TypeError, ValueError):
            pass
    items = []
    for node in root.findall(".//Legend_Elements/Labels"):
        xmlValue = node.attrib["value"]
        try:
            classValue = actualByNumber.get(float(xmlValue), xmlValue)
        except ValueError:
            classValue = xmlValue
        items.append({"value": classValue, "label": node.attrib.get("label", xmlValue), "order": int(node.attrib.get("order", len(items) + 1))})
    items.sort(key=lambda item: item["order"])
    if not items:
        raise ValueError("No Key 7 unique values were found.")
    for index, item in enumerate(items):
        position = 0.5 if len(items) == 1 else index / (len(items) - 1)
        red, green, blue = interpolateLegendColor(segments, position)
        item["color"] = [red, green, blue, 100.0]
    ramp = {"type": "CIMMultipartColorRamp", "colorRamps": [{"type": "CIMLinearContinuousColorRamp", "colorSpace": {"type": "CIMICCColorSpace", "url": "Default RGB"}, "fromColor": {"type": "CIMRGBColor", "values": [low[0], low[1], low[2], 100.0]}, "toColor": {"type": "CIMRGBColor", "values": [high[0], high[1], high[2], 100.0]}} for low, high in segments], "weights": [1 for _ in segments]}
    return root, items, ramp

def buildXmlOrderedRandomUniqueValues(mapLegendXml):
    """Build stable Key 8 random colors while preserving XML order."""
    root = ET.fromstring(mapLegendXml)
    nodes = root.findall(".//Legend_Elements/Labels")
    ordered = sorted(nodes, key=lambda node: int(node.attrib.get("order", 0)))
    xmlValues = [node.attrib["value"] for node in ordered]
    _, generated, ramp = buildDeterministicRandomUniqueValues(xmlValues, mapLegendXml)
    generatedByValue = {str(item["value"]): item for item in generated}
    items = []
    for index, node in enumerate(ordered, start=1):
        value = node.attrib["value"]
        generatedItem = generatedByValue[value]
        items.append({"value": value, "label": node.attrib.get("label", value), "order": int(node.attrib.get("order", index)), "color": generatedItem["color"]})
    if not items:
        raise ValueError("No Key 8 unique values were found.")
    return root, items, ramp

def parseProgressiveLegendClasses(mapLegendXml):
    """Parse Key 6 manual classes and assign progressive ramp colors."""
    root = ET.fromstring(mapLegendXml)
    colorRamp = root.find("ColorRampType")
    if colorRamp is None:
        raise ValueError(
            "ColorRampType was not found in mapLegendXml."
        )
    if colorRamp.attrib.get("name") != "Progressive":
        raise ValueError(
            "Expected a Progressive color ramp for mapLegendKey 6, "
            f"but found {colorRamp.attrib.get('name')}."
        )
    lowerColors = colorRamp.findall("LowerColor")
    upperColors = colorRamp.findall("UpperColor")
    if len(lowerColors) != len(upperColors) or len(lowerColors) == 0:
        raise ValueError(
            "The progressive color ramp requires matching non-empty "
            "LowerColor and UpperColor elements."
        )
    colorSegments = []
    for lowerColor, upperColor in zip(lowerColors, upperColors):
        colorSegments.append((
            (
                int(lowerColor.attrib["red"]),
                int(lowerColor.attrib["green"]),
                int(lowerColor.attrib["blue"])
            ),
            (
                int(upperColor.attrib["red"]),
                int(upperColor.attrib["green"]),
                int(upperColor.attrib["blue"])
            )
        ))
    classes = []
    for labelNode in root.findall(".//Legend_Elements/Labels"):
        classes.append({
            "lower": float(labelNode.attrib["lower_value"]),
            "upper": float(labelNode.attrib["upper_value"]),
            "label": labelNode.attrib["label"],
            "order": int(
                labelNode.attrib.get("order", len(classes) + 1)
            )
        })
    classes.sort(key=lambda item: item["order"])
    if len(classes) == 0:
        raise ValueError(
            "No progressive legend classes were found for mapLegendKey 6."
        )
    for index, progressiveClass in enumerate(classes):
        position = (
            0.5 if len(classes) == 1
            else index / (len(classes) - 1)
        )
        red, green, blue = interpolateLegendColor(
            colorSegments,
            position
        )
        progressiveClass["color"] = [
            red, green, blue, 100.0
        ]
    return root, classes, colorSegments

def parseDefinedUniqueValues(mapLegendXml):
    """Parse MapLegendKey 2 Defined unique values in XML order."""
    root = ET.fromstring(mapLegendXml)
    colorRamp = root.find("ColorRampType")
    if colorRamp is None:
        raise ValueError(
            "ColorRampType was not found in mapLegendXml."
        )
    if colorRamp.attrib.get("name") != "Defined":
        raise ValueError(
            "Expected a Defined color ramp for mapLegendKey 2, "
            f"but found {colorRamp.attrib.get('name')}."
        )
    uniqueValues = []
    for labelNode in root.findall(
        ".//Legend_Elements/Labels"
    ):
        colorNode = labelNode.find("Color")
        if colorNode is None:
            raise ValueError(
                "A mapLegendKey 2 Labels element does not "
                "contain a Color element."
            )
        value = labelNode.attrib.get("value")
        if value is None:
            raise ValueError(
                "A mapLegendKey 2 Labels element does not "
                "contain a value attribute."
            )
        uniqueValues.append({
            "value": value,
            "label": labelNode.attrib.get("label", value),
            "order": int(
                labelNode.attrib.get(
                    "order",
                    len(uniqueValues) + 1
                )
            ),
            "color": [
                int(colorNode.attrib["red"]),
                int(colorNode.attrib["green"]),
                int(colorNode.attrib["blue"]),
                100.0
            ]
        })
    uniqueValues.sort(key=lambda item: item["order"])
    if len(uniqueValues) == 0:
        raise ValueError(
            "No Defined unique values were found for "
            "mapLegendKey 2."
        )
    for index, uniqueValue in enumerate(uniqueValues):
        tlogger.info(
            f"Defined unique value {index}: "
            f"value={uniqueValue['value']}, "
            f"label={uniqueValue['label']}, "
            f"order={uniqueValue['order']}, "
            f"color={uniqueValue['color']}"
        )
    return root, uniqueValues

def parseDefinedLegendClasses(
    mapLegendXml
):
    """
    Parse Custom Classes - Defined legend classes.

    Returns classes in ascending numeric order for the CIM renderer,
    while retaining the WSS display order for determining whether
    ArcGIS Pro should display the legend ascending or descending.
    """
    root = ET.fromstring(
        mapLegendXml
    )

    colorRamp = root.find(
        "ColorRampType"
    )

    if colorRamp is None:
        raise ValueError(
            "ColorRampType was not found "
            "in mapLegendXml."
        )

    if colorRamp.attrib.get("name") != "Defined":
        raise ValueError(
            "Expected a Defined color ramp for "
            f"mapLegendKey 1, but found "
            f"{colorRamp.attrib.get('name')}."
        )

    labelNodes = root.findall(
        ".//Legend_Elements/Labels"
    )

    if len(labelNodes) == 0:
        raise ValueError(
            "No Legend_Elements/Labels were found "
            "for mapLegendKey 1."
        )

    definedClasses = []

    for labelNode in labelNodes:
        colorNode = labelNode.find(
            "Color"
        )

        if colorNode is None:
            raise ValueError(
                "A mapLegendKey 1 Labels element "
                "does not contain a Color element."
            )

        definedClass = {
            "lower": float(
                labelNode.attrib["lower_value"]
            ),
            "upper": float(
                labelNode.attrib["upper_value"]
            ),
            "label": labelNode.attrib["label"],
            "order": int(
                labelNode.attrib.get(
                    "order",
                    len(definedClasses) + 1
                )
            ),
            "color": [
                int(colorNode.attrib["red"]),
                int(colorNode.attrib["green"]),
                int(colorNode.attrib["blue"]),
                100.0
            ]
        }

        definedClasses.append(
            definedClass
        )

    # ArcGIS stores class breaks in numeric ascending order.
    rendererClasses = sorted(
        definedClasses,
        key=lambda item: (
            item["upper"],
            item["lower"]
        )
    )

    # Determine the intended WSS presentation order.
    wssClasses = sorted(
        definedClasses,
        key=lambda item: item["order"]
    )

    showInAscendingOrder = True

    if len(wssClasses) > 1:
        showInAscendingOrder = (
            wssClasses[0]["upper"]
            <= wssClasses[-1]["upper"]
        )

    tlogger.info(
        "Defined legend class count="
        f"{len(rendererClasses)}"
    )

    tlogger.info(
        "Defined legend display order="
        + (
            "ascending"
            if showInAscendingOrder
            else "descending"
        )
    )

    for index, definedClass in enumerate(
        rendererClasses
    ):
        tlogger.info(
            f"Defined class {index}: "
            f"lower={definedClass['lower']}, "
            f"upper={definedClass['upper']}, "
            f"label={definedClass['label']}, "
            f"order={definedClass['order']}, "
            f"color={definedClass['color']}"
        )

    return (
        root,
        rendererClasses,
        showInAscendingOrder
    )

# Cache exact Key 3 classifications for the current application process.
# ArcGIS Pro vector, QGIS vector, and ArcGIS Pro raster all request the same
# breaks from the same rating series during one generateaggregation request.
_naturalBreaksCache = {}


def calculateNaturalBreaks(values, requestedClassCount):
    """
    Calculate exact Jenks natural breaks for MapLegendKey 3.

    The previous implementation expanded every map-unit rating into an
    O(N^2 * K) pure-Python dynamic program. Statewide numeric ratings can
    contain many repeated rounded values, so that algorithm spent roughly
    90 seconds calculating five classes and then repeated the same work for
    ArcGIS Pro vector, QGIS vector, and ArcGIS Pro raster outputs.

    This version preserves duplicate-value weights, but performs the dynamic
    program over U unique values using NumPy vector operations. Complexity is
    O(K * U^2), where U is normally far smaller than N. Results are cached so
    all outputs reuse the first exact classification.

    Returns classCount + 1 boundaries. The first value is the dataset minimum;
    remaining values are class upper bounds.
    """
    import numpy as np

    numericValues = np.asarray(
        [float(value) for value in values],
        dtype=np.float64
    )
    if numericValues.size == 0:
        raise ValueError(
            "No rating values are available for natural-break classification."
        )
    if not np.isfinite(numericValues).all():
        numericValues = numericValues[np.isfinite(numericValues)]
    if numericValues.size == 0:
        raise ValueError(
            "No finite rating values are available for natural-break classification."
        )

    uniqueValues, valueCounts = np.unique(
        numericValues,
        return_counts=True
    )
    classCount = min(int(requestedClassCount), int(uniqueValues.size))
    if classCount < 1:
        raise ValueError(
            f"Invalid natural-break class count: {classCount}"
        )

    # Rounded SSURGO ratings produce compact keys. Including counts preserves
    # the same statistical weight as the original expanded map-unit series.
    cacheKey = (
        classCount,
        uniqueValues.tobytes(),
        valueCounts.tobytes()
    )
    cachedBreaks = _naturalBreaksCache.get(cacheKey)
    if cachedBreaks is not None:
        tlogger.info(
            "Reused cached natural breaks: "
            f"values={numericValues.size}, unique={uniqueValues.size}, "
            f"classes={classCount}"
        )
        return list(cachedBreaks)

    if classCount == 1:
        breaks = [float(uniqueValues[0]), float(uniqueValues[-1])]
        _naturalBreaksCache[cacheKey] = tuple(breaks)
        return breaks

    # Prefix sums let variance for every candidate interval [start, end]
    # be calculated without looping over the observations in that interval.
    weights = valueCounts.astype(np.float64)
    weightedValues = weights * uniqueValues
    weightedSquares = weightedValues * uniqueValues
    prefixWeight = np.concatenate(([0.0], np.cumsum(weights)))
    prefixValue = np.concatenate(([0.0], np.cumsum(weightedValues)))
    prefixSquare = np.concatenate(([0.0], np.cumsum(weightedSquares)))

    uniqueCount = int(uniqueValues.size)
    previousCost = np.full(uniqueCount + 1, np.inf, dtype=np.float64)
    previousCost[0] = 0.0
    splitRows = [None] * (classCount + 1)

    for currentClass in range(1, classCount + 1):
        currentCost = np.full(uniqueCount + 1, np.inf, dtype=np.float64)
        currentSplits = np.zeros(uniqueCount + 1, dtype=np.int32)

        # At least currentClass unique values are needed for currentClass
        # non-empty classes.
        for endIndex in range(currentClass, uniqueCount + 1):
            starts = np.arange(
                currentClass - 1,
                endIndex,
                dtype=np.int32
            )
            intervalWeight = prefixWeight[endIndex] - prefixWeight[starts]
            intervalValue = prefixValue[endIndex] - prefixValue[starts]
            intervalSquare = prefixSquare[endIndex] - prefixSquare[starts]
            intervalVariance = (
                intervalSquare
                - ((intervalValue * intervalValue) / intervalWeight)
            )
            # Floating-point cancellation can create tiny negative values.
            intervalVariance = np.maximum(intervalVariance, 0.0)
            candidates = previousCost[starts] + intervalVariance
            bestOffset = int(np.argmin(candidates))
            currentCost[endIndex] = candidates[bestOffset]
            currentSplits[endIndex] = starts[bestOffset]

        previousCost = currentCost
        splitRows[currentClass] = currentSplits

    breaks = [0.0] * (classCount + 1)
    breaks[0] = float(uniqueValues[0])
    breaks[classCount] = float(uniqueValues[-1])
    endIndex = uniqueCount
    for currentClass in range(classCount, 1, -1):
        splitIndex = int(splitRows[currentClass][endIndex])
        # splitIndex is the zero-based start of the current class. The prior
        # unique value is therefore the upper bound of the preceding class.
        breaks[currentClass - 1] = float(uniqueValues[splitIndex - 1])
        endIndex = splitIndex

    _naturalBreaksCache[cacheKey] = tuple(breaks)
    # Bound cache growth in long-running UI sessions while retaining all
    # classifications needed by the active and recent rating requests.
    if len(_naturalBreaksCache) > 32:
        oldestKey = next(iter(_naturalBreaksCache))
        if oldestKey != cacheKey:
            _naturalBreaksCache.pop(oldestKey, None)

    tlogger.info(
        "Calculated optimized natural breaks: "
        f"values={numericValues.size}, unique={uniqueValues.size}, "
        f"classes={classCount}, breaks={breaks}"
    )
    return breaks

def interpolateLegendColor(
    colorSegments,
    position
):
    """
    Interpolate an RGB color across the multipart WSS color ramp.

    position must be between 0.0 and 1.0.
    """

    if not colorSegments:
        raise ValueError(
            "No color segments are available."
        )

    position = max(
        0.0,
        min(1.0, float(position))
    )

    segmentCount = len(colorSegments)

    # Ensure the final class receives the exact final ramp color.
    if position >= 1.0:
        return colorSegments[-1][1]

    scaledPosition = position * segmentCount
    segmentIndex = min(
        int(scaledPosition),
        segmentCount - 1
    )

    segmentPosition = (
        scaledPosition - segmentIndex
    )

    lowerRgb, upperRgb = (
        colorSegments[segmentIndex]
    )

    red = (
        lowerRgb[0]
        + ((upperRgb[0] - lowerRgb[0])
           * segmentPosition)
    )

    green = (
        lowerRgb[1]
        + ((upperRgb[1] - lowerRgb[1])
           * segmentPosition)
    )

    blue = (
        lowerRgb[2]
        + ((upperRgb[2] - lowerRgb[2])
           * segmentPosition)
    )

    return (
        round(red, 6),
        round(green, 6),
        round(blue, 6)
    )

def sanitizeStrings(dirtyStrings: dict) -> dict:
    cleanStrings = {}
    for key, value in dirtyStrings.items():
        if (type(value) == str and key not in ['nasisrulename', 'primaryconstraint', 'secondaryconstraint']):
            cleanStrings.update({key: value.lower().strip()})
        else:
            cleanStrings.update({key: value})
    return cleanStrings

def fetchAllComps(aggregationParameters: dict) -> bool:
    return (aggregationParameters["aggregationmethod"] == "minimum or maximum" or
            aggregationParameters["aggregationmethod"] == "most limiting" or
            aggregationParameters["aggregationmethod"] == "least limiting") and aggregationParameters["componentpercentagecutoff"] is None

def monthSequence(month: str) -> int:
    """Convert month string into a int value"""
    month = str(month).lower()
    switcher = {
        "january"   : 1,
        "february"  : 2,
        "march"     : 3,
        "april"     : 4,
        "may"       : 5,
        "june"      : 6,
        "july"      : 7,
        "august"    : 8,
        "september" : 9,
        "october"   : 10,
        "november"  : 11,
        "december"  : 12
    }

    if not month in switcher:
        raise KeyError("Invalid month specified")
    return switcher.get(month)

def roundHalfUp(n, decimalplace: int) -> float | int:
    """This method allows for half to round up. The rounding method is set by decimal.getcontext().rounding.
    Standard python rounding performs banker rounding I.E: 0.5 rounds to 0 instead of 1
    Real data example: 1.325 rounds to 1.32 instead of 1.33."""
    value = round(Decimal(f"{n}"), decimalplace)
    if decimalplace == 0:
        return int(value)
    else:
        return float(value)


# Background rating jobs. The page starts a rating, polls its status, and can cancel it.
_aggregationJobs = {}
_aggregationJobsLock = threading.Lock()


def startAggregationJob(request):
    """Run a rating in a background thread and return its job id."""
    jobId = uuid.uuid4().hex
    job = {"status": "running", "result": None, "cancel": threading.Event()}
    with _aggregationJobsLock:
        _aggregationJobs[jobId] = job

    def runJob():
        try:
            result = runAggregation(request, isCancelled=job["cancel"].is_set)
            job["result"] = result
            if result.get("cancelled"):
                job["status"] = "cancelled"
            elif result.get("status"):
                job["status"] = "done"
            else:
                job["status"] = "failed"
        except Exception as ex:
            job["result"] = {"status": False, "message": "Unable to perform aggregation", "errormessage": str(ex)}
            job["status"] = "failed"

    threading.Thread(target=runJob, daemon=True).start()
    return {"status": True, "message": "Rating started", "jobid": jobId}


def aggregationJobProgress(request):
    """Report a rating job's status. A finished job's result is returned once, then forgotten."""
    jobId = request.get("jobid")
    with _aggregationJobsLock:
        job = _aggregationJobs.get(jobId)
        if job is None:
            return {"status": False, "message": "Unknown rating job", "errormessage": "The rating job was not found."}
        if job["status"] != "running":
            del _aggregationJobs[jobId]
    response = {"status": True, "jobstatus": job["status"]}
    if job["status"] != "running":
        response["result"] = job["result"]
    return response


def cancelAggregationJob(request):
    """Ask a running rating to stop. It stops before its table is written."""
    jobId = request.get("jobid")
    with _aggregationJobsLock:
        job = _aggregationJobs.get(jobId)
    if job is None:
        return {"status": False, "message": "Unknown rating job", "errormessage": "The rating job was not found."}
    job["cancel"].set()
    return {"status": True, "message": "Cancelling"}
